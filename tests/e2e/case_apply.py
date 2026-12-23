"""T39 · Automatic application through the dashboard and the `submitter`.

Criteria: AC-01, AC-03, AC-10, AC-15, AC-20, AC-22, AC-31, AC-33, AC-34 and the time of the list
(spec §6). The stack is temporary (apply_stack.py): this file never uses the running app, and no
request leaves the computer. The cases use one stack and run in the order of this file.

  JN_PYTHON=<python with backend/requirements.txt> bash tests/e2e/run.sh apply
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tools")]

import apply_process                                 # noqa: E402

apply_process.isolate()                              # before each import of `backend`

import _suite                                        # noqa: E402
from _suite import case                              # noqa: E402
from apply_stack import apply_stack, wait_for        # noqa: E402

PIN, MEMBER_PIN = "4821", "7359"
PAUSE_SECONDS = 125          # more than the pause between two Submissions (2 minutes)
STOP_SECONDS = 5             # spec §6: no new Submission after this time
LIST_ROWS, LIST_READS, LIST_LIMIT_SECONDS = 500, 60, 1.0
WHY = "Why do you want to work with us?"
PROCESSING = apply_process.CONSENTS[0]["text"]
CAPTCHA = '<div class="g-recaptcha" data-sitekey="invented"></div>'
VALUES = {"First Name": "Erika", "Last Name": "Muster", "Email": "erika@example.test",
          "Location": "Berlin"}


class Run:
    """What the cases share."""
    stack = page = None
    sites, records = {}, {}
    external = []   # each answer that the dashboard got from another computer


# ── data ─────────────────────────────────────────────────────────────────────

def as_owner(action):
    """`action(db)` in the account of the owner, in the temporary database."""
    from backend.accounts import context as mt
    from backend.models import db as models
    if models.DATABASE_URL != Run.stack.database_url:
        raise RuntimeError("this is not the temporary database")
    with mt.unscoped(), models.SessionLocal() as db:
        owner = db.query(models.Account).filter(models.Account.role == "owner").one().id
    with mt.use_account(owner), models.SessionLocal() as db:
        result = action(db)
        db.commit()
        return result


def seed_account(db):
    """A confirmed Master CV and the local AI Provider."""
    from backend.tests.r4_support import set_setting
    from backend.tests.test_apply_documents import _master
    set_setting(db, "llm_provider", "ollama")
    set_setting(db, "llm_model", "invented-model")
    _master(db)


def add_job(title, **site_options) -> str:
    """A vacancy of a career page with its own local Employer Form. The id of the vacancy."""
    from backend.tests.apply_fixtures import make_job
    from backend.tests.apply_form_server import FormServer
    from backend.tests.test_apply_documents import ENGLISH_JOB
    site = Run.sites[title] = FormServer(description=f"<p>{ENGLISH_JOB}</p>", **site_options)
    company = f"{title.split()[0]} GmbH"
    return as_owner(lambda db: str(make_job(
        db, source="direct", url=site.url(), company=company, title=title,
        description=ENGLISH_JOB, location="Berlin").id))


# ── requests ─────────────────────────────────────────────────────────────────

def program(method, path, body=None):
    """(status, reply) for a program with the API key, for example an AI client."""
    request = urllib.request.Request(
        f"{Run.stack.url}/api{path}", method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"X-API-Key": Run.stack.key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.status, json.loads(reply.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"null")


def person(method, path, body=None, page=None):
    """(status, reply) with the cookies of the browser."""
    reply = (page or Run.page).request.fetch(
        f"{Run.stack.url}/api{path}", method=method,
        **({} if body is None else {"data": body}))
    kind = reply.headers.get("content-type", "")
    return reply.status, reply.json() if "json" in kind else reply.body()


def find_row(name, title) -> dict:
    """The row of a list. The lists have no content, thus they need no PIN."""
    after = ""
    while after is not None:
        page = program("GET", f"/apply/{name}?limit=100{after and f'&after={after}'}")[1]
        found = next((row for row in page["items"] if row["title"] == title), None)
        if found:
            return found
        after = page["next_cursor"]
    return {}


def application(title) -> dict:
    return find_row("applications", title)


def code_of(reply) -> str:
    return reply.get("code", "") if isinstance(reply, dict) else ""


# ── the dashboard ────────────────────────────────────────────────────────────

def region(name):
    return Run.page.get_by_role("region", name=name, exact=True)


def press(scope, name):
    scope.get_by_role("button", name=name).first.click()


def dialog():
    return Run.page.get_by_role("dialog")


def confirm(name):
    dialog().get_by_role("button", name=name, exact=True).click()


def type_pin(pin=PIN):
    dialog().get_by_text("Enter your PIN").wait_for()
    dialog().locator("input").first.click()
    Run.page.keyboard.type(pin, delay=40)
    dialog().wait_for(state="detached")


def picture(name):
    """A screenshot for a person, only if JN_E2E_OUT names a folder. All data is invented."""
    if os.environ.get("JN_E2E_OUT"):
        Run.page.screenshot(path=str(Path(os.environ["JN_E2E_OUT"]) / f"apply_{name}.png"))


def open_screen(path):
    Run.page.goto(f"{Run.stack.url}{path}", wait_until="networkidle")


def prepare(title):
    """The button on the Jobs screen, then the preparation to its end."""
    open_screen("/feed")
    Run.page.get_by_text(title, exact=True).first.click()
    press(Run.page, "Prepare application")
    Run.page.get_by_role("link", name="Open application").wait_for()
    return wait_for(lambda: (row := application(title)).get("status") not in (None, "preparing")
                    and row, f"{title} is prepared", 90)


def open_application(title):
    open_screen("/apply")
    Run.page.get_by_text(title, exact=True).first.click()
    region("Application review").wait_for()
    return region("Application review")


def answer_required(review):
    """Give each missing answer as a Verified Answer, as the Job Seeker does."""
    for text, value in VALUES.items():
        group = review.get_by_role("group", name=text, exact=True)
        if "No answer yet" not in group.inner_text():
            continue
        group.get_by_role("textbox").first.fill(value)
        press(group, "Save as Verified Answer")
        group.get_by_text("Verified Answer", exact=False).first.wait_for()
        wait_for(lambda: "No answer yet" not in group.inner_text(), f"{text} is saved", 30)


def answer_visa(review):
    group = review.get_by_role("group", name="Do you need visa sponsorship for Germany?")
    if "No answer yet" not in group.inner_text():
        return
    group.get_by_role("button", name="Answer:").or_(group.get_by_role("combobox")).first.click()
    Run.page.get_by_role("option", name="No", exact=True).click()
    press(group, "Save as Verified Answer")
    wait_for(lambda: "No answer yet" not in group.inner_text(), "the visa answer is saved", 30)


def accept_required_consent(review):
    box = review.get_by_role("checkbox", name=PROCESSING)
    if not box.is_checked():
        box.click()
        wait_for(box.is_checked, "the consent is accepted", 30)


def approve(title):
    """Approve in the dashboard. The first Approval asks for the current employer."""
    review = region("Application review")
    accept_required_consent(review)
    button = review.get_by_role("button", name="Approve", exact=True)
    wait_for(button.is_enabled, f"{title} can be approved: {review.inner_text()[-600:]}", 30)
    button.click()
    asked = dialog().get_by_role("button", name="I have no current employer")
    wait_for(lambda: asked.is_visible() or application(title)["status"] != "ready", "a reply", 30)
    if asked.is_visible():
        asked.click()
        dialog().wait_for(state="detached")
        button.click()
    wait_for(lambda: application(title)["status"] != "ready", f"{title} is approved", 30)


def submission(title) -> dict:
    return find_row("submissions", title)


def sent_state(title, *states, seconds=90):
    return wait_for(lambda: (row := submission(title)).get("status") in states and row,
                    f"{title} is {states}", seconds)


# ── cases ────────────────────────────────────────────────────────────────────

@case("apply-pin")
def _(c):
    """AC-33, AC-34: a program with the API key cannot set a PIN or open the content."""
    account = program("GET", "/auth/me")[1]["account"]["id"]
    status, _reply = program("PATCH", f"/accounts/{account}", {"pin": "1111"})
    c.check("a program cannot set the PIN", status == 403, status)
    status, reply = person("GET", "/apply/verified-answers")
    c.eq("without a PIN the dashboard asks for one", (status, code_of(reply)),
         (403, "apply.pin_not_set"))
    c.eq("a person sets the PIN", person("PATCH", f"/accounts/{account}", {"pin": PIN})[0], 200)
    status, _reply = program("PATCH", f"/accounts/{account}", {"pin": "1111", "current_pin": PIN})
    c.check("a program cannot change the PIN", status == 403, status)


@case("apply-send")
def _(c):
    """AC-01, AC-03, AC-33, AC-34: prepare, answer, approve and send the approved bytes."""
    title = "Alpha Engineer"
    add_job(title)
    started = time.monotonic()
    row = prepare(title)
    c.note(f"preparation: {time.monotonic() - started:.1f} s, status {row['status']}")
    c.check("the local AI Provider wrote the documents",
            len(Run.stack.ai.prompts) >= 3, f"{len(Run.stack.ai.prompts)} calls")

    open_screen("/apply")
    Run.page.get_by_text(title, exact=True).first.click()
    type_pin()
    review = region("Application review")
    review.wait_for()
    picture("review")
    text = review.inner_text()
    for name in ("Open CV", "Open cover letter"):
        c.check(f"the review has {name}", review.get_by_role("button", name=name).count() == 1)
    c.check("each question shows", all(q in text for q in (*VALUES, WHY)), text[:300])
    c.check("the Open Answer is marked as a draft of the model",
            "Model draft" in review.get_by_role("group", name=WHY).inner_text())
    status, reply = program("GET", f"/apply/applications/{row['id']}")
    c.eq("a program cannot read the content", (status, code_of(reply)), (403, "apply.human_only"))
    answer_required(review)
    answer_visa(review)
    accept_required_consent(review)
    shown = person("GET", f"/apply/applications/{row['id']}")[1]
    c.check("each consent shows its text",
            all(item["text"] in text for item in apply_process.CONSENTS))
    c.eq("only the necessary consent is accepted",
         [item["accepted"] for item in shown["consents"]], [True, False])
    c.eq("a program cannot approve", program(
        "POST", f"/apply/applications/{row['id']}/approval",
        {"snapshot_sha256": shown["current_snapshot"]["sha256"]})[0], 403)
    c.eq("a program cannot get the Tailored CV",
         program("GET", f"/resumes/{shown['resume_id']}/pdf")[0], 403)
    documents = {name: person(
        "GET", f"/apply/snapshots/{shown['current_snapshot']['id']}/documents/{name}")[1]
        for name in ("cv", "cover-letter")}
    c.eq("no application went out before the Approval", Run.sites[title].applications, [])

    approve(title)
    started = time.monotonic()
    found = sent_state(title, "confirmed", "failed", "handoff", "unconfirmed", "cancelled")
    c.eq("the employer confirmed it", (found["status"], found["reason_code"]), ("confirmed", None))
    c.note(f"Approval to result: {time.monotonic() - started:.1f} s")
    received = Run.sites[title].applications
    c.eq("the form got one application", len(received), 1)
    if received:
        files = {name: hashlib.sha256(data[2]).hexdigest()
                 for name, data in received[0]["files"].items()}
        c.eq("the form got the approved bytes", files, {
            "resume": hashlib.sha256(documents["cv"]).hexdigest(),
            "cover_letter": hashlib.sha256(documents["cover-letter"]).hexdigest()})
        fields = received[0]["fields"]
        c.eq("the form got the approved answers",
             [fields.get(name) for name in ("first_name", "last_name", "email", "question_1001")],
             [["Erika"], ["Muster"], ["erika@example.test"], ["0"]])
        why = next(q["value"] for q in shown["questions"] if q["text"] == WHY)
        c.eq("the form got the approved Open Answer", fields.get("question_1003"), [why])
        c.check("the accepted consent went out",
                any("processing_consent" in name for name in fields), list(fields))
        c.check("no retention consent went out", not any("retention" in name for name in fields),
                list(fields))
    c.eq("the Application is submitted", application(title)["status"], "submitted")
    Run.records[title] = shown


@case("apply-record")
def _(c):
    """AC-20: the record shows the exact copy, also after a change of the Master CV."""
    from backend.models.db import Resume

    title = "Alpha Engineer"

    def change(db):
        master = db.query(Resume).filter(Resume.is_base.is_(True),
                                         Resume.master_confirmed_hash.isnot(None)).one()
        before = dict(master.json_data)
        master.json_data = {**before, "summary": "A later text of the Master CV."}
        return before

    before = as_owner(change)
    try:
        open_screen("/apply")
        item = region("Submissions").get_by_role("listitem").filter(has_text=title)
        press(item, "Show record")
        record = region("Submission record")
        record.get_by_text("Confirmation of the employer").wait_for()
        picture("record")
        text = record.inner_text()
        for value in ("INVENTED-42", "erika@example.test", "Method: Approval", "Finished",
                      "· Accepted", "· Not accepted"):
            c.check(f"the record shows {value}", value in text, text[:200])
        c.check("the record has the link of the form", record.get_by_role(
            "link", name="Open the Employer Form").get_attribute("href")
            == Run.sites[title].url())
        c.check("a later change is not in the record", "A later text" not in text)
        snapshot = Run.records[title]["current_snapshot"]["id"]
        c.eq("the stored CV is still the sent CV", hashlib.sha256(
            person("GET", f"/apply/snapshots/{snapshot}/documents/cv")[1]).hexdigest(),
            hashlib.sha256(Run.sites[title].applications[0]["files"]["resume"][2]).hexdigest())
    finally:
        def restore(db):
            db.query(Resume).filter(Resume.is_base.is_(True), Resume.master_confirmed_hash.isnot(
                None)).one().json_data = before
        as_owner(restore)


@case("apply-stop")
def _(c):
    """AC-15: the stop needs no PIN, the queue stays, and the resume shows it first."""
    title = "Bravo Developer"
    add_job(title)
    prepare(title)
    open_application(title)
    approve(title)   # the pause after the last Submission keeps it in the queue
    c.eq("the Submission waits in the queue", submission(title)["status"], "queued")
    Run.page.context.clear_cookies(name="jn_account")   # the unlock of this browser ends
    open_screen("/apply")
    press(region("Sending"), "Stop all")
    region("Sending").get_by_text("All sending is stopped").wait_for()
    c.check("the stop asks for no PIN", dialog().count() == 0)

    Run.stack.move_clock(PAUSE_SECONDS)
    time.sleep(STOP_SECONDS + 3)
    c.eq("nothing goes out after the stop",
         (submission(title)["status"], Run.sites[title].applications), ("queued", []))

    press(region("Sending"), "Resume")
    queue = region("Resume sending")
    queue.get_by_role("listitem").filter(has_text=title).wait_for()
    picture("resume")
    c.eq("the queue shows before sending continues", Run.sites[title].applications, [])
    press(queue, "Continue sending")
    type_pin()
    found = sent_state(title, "confirmed", "failed", "handoff", "unconfirmed", "cancelled")
    c.eq("the Submission continues after the resume", found["status"], "confirmed")
    c.eq("the form got one application", len(Run.sites[title].applications), 1)


@case("apply-handoff")
def _(c):
    """AC-10: a CAPTCHA stops the Submission. The Job Seeker gets all parts and finishes it."""
    title = "Charlie Architect"
    add_job(title, extra=CAPTCHA)
    prepare(title)
    open_application(title)
    approve(title)
    Run.stack.move_clock(PAUSE_SECONDS)
    found = sent_state(title, "confirmed", "failed", "handoff", "unconfirmed", "cancelled")
    c.eq("the system stops at the CAPTCHA", (found["status"], found["reason_code"]),
         ("handoff", "captcha_required"))
    c.eq("the form got nothing", Run.sites[title].applications, [])

    open_application(title)
    panel = region("Handoff")
    panel.wait_for()
    picture("handoff")
    text = panel.inner_text()
    c.check("the reason shows", "CAPTCHA" in text, text[:200])
    c.eq("the link of the form shows", panel.get_by_role("link").first.get_attribute("href"),
         Run.sites[title].url())
    for name in ("Open CV", "Open cover letter"):
        c.check(f"the Handoff has {name}", panel.get_by_role("button", name=name).count() == 1)
    with Run.page.expect_download() as download:
        press(panel, "Open CV")
    c.check("the CV is a PDF", Path(download.value.path()).read_bytes().startswith(b"%PDF"))
    c.check("the answers have a copy button",
            panel.get_by_role("button", name=re.compile("^Copy the answer")).count() >= 5)
    press(panel, "I submitted it myself")
    confirm("Mark as submitted")
    wait_for(lambda: application(title)["status"] == "submitted", "it is marked", 30)
    c.eq("it is sent by hand", application(title)["submitted_via"], "manual")


@case("apply-delete-copies")
def _(c):
    """AC-31: the documents and answers go away. The company, the title and the result stay."""
    title = "Alpha Engineer"
    open_screen("/apply")
    press(region("Submissions").get_by_role("listitem").filter(has_text=title), "Show record")
    record = region("Submission record")
    record.get_by_role("button", name="Delete copies").click()
    c.check("the question names the backups", "backup" in dialog().inner_text())
    confirm("Delete copies")
    region("Submission record").get_by_text("The copies are deleted.").wait_for()
    text = region("Submission record").inner_text()
    c.check("the title, the company and the result stay",
            all(v in text for v in (title, "Alpha GmbH", "Confirmed")), text[:300])
    c.check("the answers are not there", "erika@example.test" not in text)
    old = Run.records[title]
    c.eq("the stored document is not there", person(
        "GET", f"/apply/snapshots/{old['current_snapshot']['id']}/documents/cv")[0], 404)
    c.eq("the Tailored CV is not there", person("GET", f"/resumes/{old['resume_id']}")[0], 404)


@case("apply-list-time")
def _(c):
    """Spec §6: p95 of the list with 500 Applications is 1 s at most, and the screen opens."""
    from backend.tests.apply_fixtures import make_job, make_package

    def fill(db):
        for n in range(LIST_ROWS):
            make_package(db, make_job(db, title=f"Role {n}"), title=f"Role {n}",
                         company=f"Company {n} GmbH", company_key=f"company {n}")

    as_owner(fill)
    times = []
    for n in range(LIST_READS):
        started = time.perf_counter()
        status, page = program("GET", "/apply/applications?limit=100")
        times.append(time.perf_counter() - started)
        if status != 200 or len(page["items"]) != 100:
            c.check("the list answers", False, f"{status}, read {n}")
            return
    p95 = sorted(times)[max(0, -(-len(times) * 95 // 100) - 1)]
    c.note(f"list with {LIST_ROWS} more Applications, {LIST_READS} reads: "
           f"p95 {p95 * 1000:.0f} ms, max {max(times) * 1000:.0f} ms")
    c.check(f"p95 is {LIST_LIMIT_SECONDS} s at most", p95 <= LIST_LIMIT_SECONDS, f"{p95:.3f} s")
    open_screen("/apply")
    started = time.perf_counter()
    Run.page.reload(wait_until="commit")
    Run.page.get_by_text(re.compile(r"^Role \d+$")).first.wait_for()
    shown = time.perf_counter() - started
    c.note(f"reload of the screen to the first row: {shown * 1000:.0f} ms")


@case("apply-other-account")
def _(c):
    """AC-22, AC-33: another account sees nothing and gets 404 for each id."""
    own = application("Bravo Developer")
    sent = submission("Bravo Developer")
    status, member = person("POST", "/accounts", {"name": "Member"})
    c.eq("a second account exists", status, 201)
    context = Run.page.context.browser.new_context()
    try:
        page = context.new_page()
        login = {"headers": {"X-API-Key": Run.stack.key}}
        page.request.post(f"{Run.stack.url}/api/auth/set-session",
                          data={"api_key": Run.stack.key})
        account = (member.get("account") or member)["id"]
        reply = page.request.post(f"{Run.stack.url}/api/auth/switch",
                                  data={"account_id": account}, **login)
        c.eq("the browser is in the second account", reply.status, 200)
        c.eq("the second account sets its PIN", person(
            "PATCH", f"/accounts/{account}", {"pin": MEMBER_PIN}, page)[0], 200)
        c.eq("the PIN of the owner of the install does not unlock it",
             person("POST", "/apply/unlock", {"pin": PIN}, page)[0] in (401, 403), True)
        c.eq("its own PIN unlocks it",
             person("POST", "/apply/unlock", {"pin": MEMBER_PIN}, page)[0], 200)
        for name in ("applications", "submissions"):
            c.eq(f"its list of {name} is empty",
                 person("GET", f"/apply/{name}", page=page)[1].get("items"), [])
        attempts = [
            ("GET", f"/apply/applications/{own['id']}", None),
            ("POST", f"/apply/applications/{own['id']}/withdraw", None),
            ("DELETE", f"/apply/applications/{own['id']}/copies", None),
            ("GET", f"/apply/submissions/{sent['id']}", None),
            ("POST", f"/apply/submissions/{sent['id']}/error-mark", None)]
        for method, path, body in attempts:
            c.eq(f"{method} {re.sub(r'[0-9a-f-]{36}', '…', path)} gives 404",
                 person(method, path, body, page)[0], 404)
    finally:
        context.close()


@case("apply-no-external-request")
def _(c):
    """The Definition of Done: the scenario contacts no external site."""
    refused = Run.stack.refused_hosts()
    # the backend always asks for this price list at its start: it proves that the guard works
    c.check("the guard refused the price list of openrouter.ai", "openrouter.ai" in refused, refused)
    c.eq("the code asked for no other host", refused - {"openrouter.ai"}, set())
    c.eq("the dashboard got no answer from another computer", Run.external, [])
    c.eq("the list of confirmed systems is empty in production", _production_systems(), set())


def _production_systems() -> set:
    from backend.apply.adapters.base import CONFIRMED_SYSTEMS
    return set(CONFIRMED_SYSTEMS)


# ── run ──────────────────────────────────────────────────────────────────────

def _open_dashboard(playwright, stack):
    browser = playwright.chromium.launch(args=[apply_process._CHROMIUM_LOCAL_ONLY])
    context = browser.new_context(viewport={"width": 1440, "height": 1400}, accept_downloads=True)
    seeds = {"jobnavigator_api_key": stack.key, "jobnavigator_welcomed": "1",
             "jobnavigator_newui_seen": "3.1"}
    context.add_init_script("".join(
        f"localStorage.setItem({json.dumps(k)},{json.dumps(v)});" for k, v in seeds.items()))
    context.route("**/api/telemetry", lambda route: route.fulfill(json={"asked": True}))
    page = context.new_page()
    page.set_default_timeout(30_000)
    page.on("response", lambda reply: Run.external.append(reply.url)
            if reply.url.startswith("http") and not reply.url.startswith(apply_process.LOCAL) else None)
    page.goto(f"{stack.url}/feed", wait_until="networkidle")
    return page


def main(filter_=None) -> int:
    from playwright.sync_api import sync_playwright

    with apply_stack() as stack, sync_playwright() as playwright:
        # not earlier: `backend` takes the address of the database at its import
        from backend.tests.test_apply_documents import CONTROL, _reply
        stack.ai.reply = _reply(answers=[
            {"question_id": "question_1003", "answer": CONTROL, "source_ref": None}])
        Run.stack = stack
        as_owner(seed_account)
        Run.page = _open_dashboard(playwright, stack)
        try:
            result = _suite.run(filter_)
            if result:
                shot = Path(os.environ.get("JN_E2E_OUT", "/tmp")) / "case_apply_failure.png"
                Run.page.screenshot(path=str(shot), full_page=True)
                print(f"screenshot: {shot}\n{stack.logs()}")
            return result
        finally:
            for site in Run.sites.values():
                site.close()


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
