# Паки для Bedrock 1.26.60

Скачать: открой файл, затем **Download raw file** (иконка ↓ справа сверху).

| Файл | Что внутри |
|---|---|
| `Dark.Mode.Client.PvP.1.26.60.mcpack` | Dark Mode целиком + узкое подмножество Client PVP (1149 файлов) |
| `Dark.UI.Mode.v1.1.7.mcpack` | Dark Mode отдельно (981 файл) |
| `Noble.PVP.1.26.60.mcpack` | Noble PVP с исправленными UI-патчами (9296 файлов) |

Все: `min_engine_version [1,26,0]`, ноль `.brarchive`, 0 битых PNG/JSON, уникальные UUID.

## Dark Mode + Client PvP

Dark Mode полностью: 937 затемнённых текстур + 13 UI-патчей (тёмные панели,
белый текст, состояния кнопок и тогглов).

Из Client PVP строго по списку:
- wool — 16 цветов
- glass + стеклянные панели — 34
- hotbar 0–8, заглушки, подсветка выбранного слота
- pickaxe / axe / shovel / hoe: wood, stone, copper, iron, gold, diamond — 24
- броня: 21 предмет + 13 слоёв
- ножницы
- 51 звуковой файл, 15 событий

Не входит: мечи, копья, молот, незеритовые инструменты и броня, прицел.

## Noble

Исправлены UI-патчи, из-за которых падал инвентарь на 1.26.60:
`center_fold/center_bg`, `player_bg`, `toolbar_background`,
`the_icon_panel/stacked_column`, `pause_screen_menu`, `info_panel`.
Свечи-торты переведены с несуществующего `textures/blocks/cake` на `cake_side`.
