@echo off
chcp 65001 >nul
echo 正在创建 capunit-scaffold 目录结构...

:: 创建根目录
mkdir capunit-scaffold

:: 创建根目录文件
type nul > capunit-scaffold\capunit_schema.json
type nul > capunit-scaffold\cli.py
type nul > capunit-scaffold\requirements.txt

:: 创建 example 目录及文件
mkdir capunit-scaffold\example
type nul > capunit-scaffold\example\FileProcessor.capunit

:: 创建 generated 目录（空目录）
mkdir capunit-scaffold\generated

:: 创建 utils 目录及文件
mkdir capunit-scaffold\utils
type nul > capunit-scaffold\utils\__init__.py
type nul > capunit-scaffold\utils\parser.py
type nul > capunit-scaffold\utils\generator.py

echo 目录结构创建完成！
echo.
tree capunit-scaffold /F
pause