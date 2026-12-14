# PvZ2_SE

Редактор сохранения PvZ2 (`pp.dat`).

## Как работать

1. Закрой игру полностью и сделай копию `pp.dat` (и `snapshot1.dat`, `snapshot2.dat`).
2. Запусти:

        python3 pvz2_editor_ru.py pp.dat                  # меню
        python3 pvz2_editor_ru.py pp.dat --all            # всё на максимум
        python3 pvz2_editor_ru.py pp.dat --world modern:34 --all -o pp_new.dat

3. Результат положи на телефон как `pp.dat` в
   `Android/data/com.ea.game.pvz2_row/files/No_Backup/`.
   Если игра вернула старый прогресс, замени так же `snapshot1.dat` и `snapshot2.dat`.

## Флаги

| Флаг | Что делает |
|---|---|
| `--info` | показать содержимое сейва |
| `--all` | всё на максимум |
| `-o ФАЙЛ` | куда сохранить (по умолчанию `<имя>_edited.dat`) |
| `--inplace` | перезаписать исходный файл (создаётся `.bak`) |
| `--coins N` `--gems N` ... | ресурсы (список в меню, пункт 1), максимум 9 999 999 |
| `--powerups N` | число каждого бонуса (0..999) |
| `--unlock-plants` | открыть все растения |
| `--plant-level N\|max` | уровень всем растениям (`--master`: мастер-уровень 200) |
| `--plant "Имя=УРОВЕНЬ"` | одно растение, можно повторять |
| `--unlock-zombies` `--unlock-costumes` `--unlock-awards` `--unlock-spots` | открыть зомби / костюмы / награды / грядки |
| `--world КАРТА:ДЕНЬ` | прогресс по картам, например `lostcity:16` или `"Pirate Seas 12"` |
| `--worlds` | список карт и число дней |
| `--plants-list` | растения с id |
| `--name ИМЯ` | имя аккаунта |
| `--set КЛЮЧ=ЗНАЧЕНИЕ` | сырая запись простого поля (осторожно) |

## Карты для `--world`

`frontlawn` (5 дн.), `egypt` (25), `pirate` (25), `cowboy` (25), `iceage` (30), `lostcity` (32), `future` (25), `dark` (20), `eighties` (32), `dino` (32), `beach` (32), `modern` (34).

Используйте на свой страх и риск. Перед заменой закрывайте игру