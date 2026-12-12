# Паки для Bedrock 1.26.60

Открой файл → **Download raw file** (↓ справа сверху) → открой в Minecraft.

| Файл | Что внутри |
|---|---|
| `DarkMode.mcpack` | Dark UI Mode, 419 файлов, 257 КБ |
| `DarkClientPvP.mcpack` | Dark + всё из Client PVP, 586 файлов, 813 КБ |
| `NoblePVP.mcpack` | Noble PVP, 9221 файл, 28 МБ |

## DarkMode

Правка оригинала v1.1.6. Исправлено 6 UI-файлов: убраны 9 ключей,
которых нет в 1.26.60. Иконка, манифест и все текстуры — авторские.

## DarkClientPvP — что взято из Client PVP

- инструменты: pickaxe / axe / shovel / hoe × wood, stone, copper, iron, gold, diamond — **24**
- ножницы — 1
- броня: 23 предмета (leather, chainmail, iron, gold, diamond, turtle + wolf)
- слои брони — 13 (chain, cloth, diamond, gold, iron, leather, turtle)
- wool — 16, стекло и панели — 34
- hotbar 0–8, заглушки, подсветка слота — 19 файлов
- звуки — 50 (dig, attack, random, levelup)

**Не входит:** мечи, копья, молот, незерит, прицел.

`sound_definitions.json` не подменяется: клиентские .ogg лежат на путях,
которые игра уже использует (`sounds/dig/cloth1` → `dig.cloth` и т.д.).

## NoblePVP

- убраны 2 выдуманных UI-ключа в каждом из 3 сабпаков
  (`player_armor_panel/controls/player_bg`, `..._preview_border`) — именно
  они давали ошибку «не удаётся найти элемент управления»
- пустые после чистки `inventory_screen.json` удалены
- незерит выпилен: 71 текстура, **кроме меча**
- `textures_list.json` почищен от висячих ссылок (23 в каждом сабпаке)

## Про ошибки со скриншотов

`ui/store_promo_timeline_screen.json` и `ui/inventory_screen.json` падали
на ключах с косой чертой. В Bedrock UI такой синтаксис не разрешается —
игра читает имя буквально, не находит контрол и валит весь пак.
В ванильных файлах 1.26.60 нет ни одного ключа со слэшем.
