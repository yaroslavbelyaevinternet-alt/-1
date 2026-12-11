# Паки для Bedrock 1.26.60

Скачать: нажми на файл, затем **Download raw file** (иконка загрузки справа сверху).

| Файл | Что внутри |
|---|---|
| `Dark.Mode.Client.PvP.1.26.60.mcpack` | Dark Mode целиком + узкое подмножество Client PVP |
| `Dark.Mode.1.26.60.mcpack` | Dark Mode отдельно |
| `Noble.PVP.1.26.60.mcpack` | Noble PVP с исправленными UI-патчами |

Все: `min_engine_version [1,26,0]`, ноль `.brarchive`, 0 битых PNG/JSON.

## Dark Mode + Client PvP

Взято из Client PVP строго по списку:
- wool — 16 цветов
- glass + стеклянные панели — 34
- hotbar 0–8, заглушки, подсветка выбранного слота
- pickaxe / axe / shovel / hoe: wood, stone, copper, iron, gold, diamond — 24
- броня: 21 предмет + 13 слоёв
- ножницы
- 51 звуковой файл, 15 событий

Не входит: мечи, копья, молот, незеритовые инструменты и броня, прицел.

## Noble

Исправлены UI-патчи, из-за которых падал инвентарь на 1.26.60
(`center_fold/center_bg`, `player_bg`, `toolbar_background` и др.),
свечи-торты переведены на существующую текстуру.
