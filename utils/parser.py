import json
import yaml
import jsonschema
import datetime
from pathlib import Path
from colorama import init, Fore, Style

# 初始化 colorama
init(autoreset=True)

class CapUnitParser:
    """CapUnit 文件解析与校验工具"""
    
    def __init__(self, schema_path: str = "./metadata/capunit_schema.json"):
        """初始化解析器
        
        Args:
            schema_path: JSON Schema 文件路径
        """
        self.schema_path = Path(schema_path)
        self.schema = self._load_schema()

    def _load_schema(self) -> dict:
        """加载 JSON Schema"""
        try:
            with open(self.schema_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            raise FileNotFoundError(f"Schema 文件不存在: {self.schema_path}")
        except json.JSONDecodeError as e:
            raise ValueError(f"Schema 文件格式错误: {e}")
        
    def _convert_dates_to_str(self, data):
        """递归将日期对象转换为字符串（修复 YAML 自动解析问题）"""
        if isinstance(data, dict):
            return {k: self._convert_dates_to_str(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._convert_dates_to_str(item) for item in data]
        elif isinstance(data, (datetime.date, datetime.datetime)):
            return data.isoformat()  # 转为 ISO 8601 字符串
        else:
            return data

    def parse(self, capunit_path: str) -> dict:
        """解析 .capunit 文件（YAML/JSON）
        
        Args:
            capunit_path: .capunit 文件路径
        
        Returns:
            解析后的 CapUnit 字典
        """
        capunit_path = Path(capunit_path)
        if not capunit_path.exists():
            raise FileNotFoundError(f"CapUnit 文件不存在: {capunit_path}")
        
        try:
            with open(capunit_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            data = self._convert_dates_to_str(data)
            return data
        except yaml.YAMLError as e:
            raise ValueError(f"CapUnit 文件解析失败: {e}")

    def validate(self, capunit_data: dict) -> bool:
        """校验 CapUnit 数据是否符合 Schema
        
        Args:
            capunit_data: 解析后的 CapUnit 字典
        
        Returns:
            校验通过返回 True，否则抛出异常
        """
        try:
            jsonschema.validate(instance=capunit_data, schema=self.schema)
            print(Fore.GREEN + "✅ CapUnit 文件校验通过")
            return True
        except jsonschema.ValidationError as e:
            error_msg = (
                f"{Fore.RED}❌ CapUnit 校验失败:\n"
                f"  错误: {e.message}\n"
                f"  字段路径: {'.'.join(map(str, e.path))}"
            )
            raise ValueError(error_msg)

    def parse_and_validate(self, capunit_path: str) -> dict:
        """解析并校验 CapUnit 文件
        
        Args:
            capunit_path: .capunit 文件路径
        
        Returns:
            校验通过的 CapUnit 字典
        """
        print(Fore.BLUE + f"🔍 解析并校验 CapUnit 文件: {capunit_path}")
        data = self.parse(capunit_path)
        self.validate(data)
        return data