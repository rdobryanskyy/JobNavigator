---
id: T31
title: "Створити екран Application зі списком і вікном PIN"
layer: "ui"
deps: ["T9"]
acs: ["AC-01", "AC-14", "AC-27", "AC-33"]
files_hint: ["frontend/src/App.jsx", "frontend/src/Shell.jsx", "frontend/src/applyApi.js", "frontend/src/screens/Apply.jsx", "frontend/src/components/apply/PinUnlock.jsx", "frontend/src/components/apply/ApplyList.jsx", "frontend/src/__tests__/applyList.test.jsx", "frontend/src/__tests__/applyPin.test.jsx"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T31 — Створити екран Application зі списком і вікном PIN

## Why

Джерела: [sad.md](../sad.md) §5 (екрани); [openapi.yaml](../contracts/openapi.yaml) `listApplications`, `getUnlock`, `unlockWithPin`.
Критерії: [AC-01, AC-14, AC-27, AC-33](../spec.md#5-acceptance-criteria).

## What

- Маршрут `/apply` і пункт меню в групі «Apply».
- `applyApi.js`: виклики поверх наявного `api.js`.
- Вікно PIN, яке повторює дію після успіху.
- Список зі станом, причиною та фільтром.

Файли:

- `frontend/src/App.jsx`
- `frontend/src/Shell.jsx`
- `frontend/src/applyApi.js`
- `frontend/src/screens/Apply.jsx`
- `frontend/src/components/apply/PinUnlock.jsx`
- `frontend/src/components/apply/ApplyList.jsx`
- `frontend/src/__tests__/applyList.test.jsx`
- `frontend/src/__tests__/applyPin.test.jsx`

## Definition of Done

- [ ] Тести завантаження, порожнього списку та помилки.
- [ ] `tests/tools/stylelint.py` дає 0.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Використати `PinPad`, `ModalPanel`, `TableRow`, `Tag`, `Notice`, `ShowMore` з `ui.jsx`; нового примітива не потрібно.
- Можна почати за контрактом до T27: тести підставляють відповіді API.
- Екран Applications (трекер) лишається. Назва пункту меню має відрізнятися від нього.
- Спільні файли: T32 (`Apply.jsx`); T33 (`Apply.jsx`); T34 (`App.jsx`). `implement` виконує ці задачі по черзі.
