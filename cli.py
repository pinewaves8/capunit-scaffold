import click
from pathlib import Path
from colorama import init, Fore, Style
from utils.parser import CapUnitParser
from utils.generator import CapUnitGenerator

# 初始化 colorama
init(autoreset=True)

# 全局配置
@click.group()
@click.version_option(version="1.0.0", prog_name="CapUnit Scaffold")
def cli():
    """CapUnit 解析/生成脚手架工具\n
    支持 CapUnit 文件解析、校验、LLM 代码生成
    """
    pass

# 校验 CapUnit 文件
@cli.command(name="validate")
@click.argument("capunit_path", type=click.Path(exists=True))
@click.option("--schema", default="metadata/capunit_schema.json", help="JSON Schema 文件路径")
def validate_capunit(capunit_path: str, schema: str):
    """校验 CapUnit 文件合法性\n
    CAPUNIT_PATH: .capunit 文件路径
    """
    try:
        parser = CapUnitParser(schema_path=schema)
        parser.parse_and_validate(capunit_path)
    except Exception as e:
        click.echo(Fore.RED + f"❌ 校验失败: {e}")
        raise click.Abort()

# 生成代码
@cli.command(name="generate")
@click.argument("capunit_path", type=click.Path(exists=True))
@click.option("--schema", default="metadata/capunit_schema.json", help="JSON Schema 文件路径")
def generate_code(capunit_path: str, schema: str):
    """解析 CapUnit 文件并生成代码\n
    CAPUNIT_PATH: .capunit 文件路径
    """
    try:
        # 1. 解析并校验
        parser = CapUnitParser(schema_path=schema)
        capunit_data = parser.parse_and_validate(capunit_path)

        # 2. 生成代码
        generator = CapUnitGenerator()
        generator.generate(capunit_data)

        click.echo(Fore.GREEN + "\n🎉 代码生成完成！输出目录: ./generated")
    except Exception as e:
        click.echo(Fore.RED + f"❌ 生成失败: {e}")
        raise click.Abort()

if __name__ == "__main__":
    cli()