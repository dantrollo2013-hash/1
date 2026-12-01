@echo off
setlocal
cd /d "%~dp0.."
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python

echo Вставь токен dmcp_ и нажми Enter (кавычки не ��ужны).
set /p TK=Токен: 
if "%TK%"=="" (
    echo Пусто, ничего не сохранено.
    pause
    exit /b 1
)

%PY% -c "import pathlib,re,sys;raw=sys.argv[1];t=re.sub(r'\s+','',raw.strip('\"\'` \t\r\n\ufeff'));p=pathlib.Path('data/dmcp.token');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(t+'\n',encoding='utf-8');print('Сохранено:',t[:5]+'…'+t[-4:],'len=',len(t))" "%TK%"

echo Проверка whoami...
%PY% scripts\dolphin_mcp.py whoami
pause
