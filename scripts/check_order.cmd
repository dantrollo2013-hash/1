@echo off
rem Порядок прогона. Запускать из C:\bot\catalog-bot.
set PY=.venv\Scripts\python.exe

echo [1/4] образцы без базы
%PY% scripts\gen_test.py || goto :fail

echo [2/4] заливка 5 карточек одного ключа
%PY% scripts\seed_pool.py --pure --only-key "слив шкур" --per-key 5 || goto :fail

echo [3/4] аудит тегов
%PY% scripts\tags_audit.py || goto :fail

echo [4/4] проверка пула
%PY% scripts\check_pool.py --sample 2 || goto :fail

echo OK
exit /b 0

:fail
echo СТОП на шаге с ошибкой, код %errorlevel%
exit /b 1
