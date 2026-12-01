@echo off
rem ASCII only: chcp inside a called batch breaks cmd file parsing.
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
