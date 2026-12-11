# Паки для Bedrock 1.26.60

## Скачивай так (важно!)

1. Открой **страницу файла** (ссылку ниже), не прямую ссылку.
2. Кнопка **Download raw file** (иконка ↓ справа сверху).
3. Скачанный файл должен называться ровно `DarkMode.mcpack`.
   Если в файловом менеджере он называется `DarkMode.mcpack.zip`
   или `DarkMode.zip` — **переименуй в `DarkMode.mcpack`**.
   Android предупредит «расширение может измениться» — согласись.

Именно из-за `.zip` Android и пишет «ЗИП нельзя импортировать»
и не находит Minecraft в «открыть с помощью».

## Файлы

| Файл | Что это |
|---|---|
| `DarkMode-original.mcpack` | **оригинал v1.1.6, не изменён ни один байт** |
| `DarkMode-min.mcpack` | оригинал + 7 исправленных UI-файлов |
| `DarkMode-flat.mcpack` | то же, но контейнер как у Dark 1.0.1 (простой zip) |
| `DarkMode-folder.zip` | тот же пак папкой — если импорт не работает вообще |
| `Dark.Mode.Client.PvP.v1.2.0.mcpack` | Dark + инструменты, wool, стекло, броня, звуки |
| `Noble.PVP.1.26.60.mcpack` | Noble с исправленными UI-патчами |

## Если .mcpack всё равно не открывается

Распакуй `DarkMode-folder.zip` в:
```
/storage/emulated/0/Android/data/com.mojang.minecraftpe/files/games/com.mojang/resource_packs/
```
Должна получиться папка `DarkMode` с `manifest.json` внутри.
В игре: Настройки → Наборы → включи Dark Mode.

## Что было исправлено

Оригинал v1.1.6 падал на 1.26.60 из-за 9 ключей, которых нет в игре
(`armor_image`, `items_panel`, `light_text_button` и др.). Один такой
ключ рушит весь пак. Они убраны, остальное не тронуто.
