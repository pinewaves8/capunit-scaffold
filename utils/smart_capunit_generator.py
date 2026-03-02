#!/usr/bin/env python3
"""
Smart CapUnit Generator - 规则+LLM双阶段生成CapUnit文件
第一阶段：规则生成结构合规的基础CapUnit
第二阶段：LLM优化内容，提升领域专业性和实用性
"""

import yaml
import json
import re
import os
import httpx
from pathlib import Path
from datetime import datetime
import argparse
from typing import Dict, Any, List, Optional, Union
import sys

# Try to import optional dependencies
try:
    import openai
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import jsonschema
    JSONSCHEMA_AVAILABLE = True
except ImportError:
    JSONSCHEMA_AVAILABLE = False


class SmartCapUnitGenerator:
    """Generates CapUnit files from natural language descriptions using 规则+LLM双阶段策略."""
    
    def __init__(
        self, 
        schema_path: str = "./metadata/capunit_schema.json", 
        llm_model: str = "gpt-4o",
        use_llm_optimize: bool = True
    ):
        """
        初始化智能生成器（规则+LLM双阶段）
        
        Args:
            schema_path: CapUnit JSON Schema文件路径
            llm_model: LLM模型名称（优先从环境变量读取）
            use_llm_optimize: 是否启用LLM优化阶段
        """
        # 规则阶段初始化
        self.schema_path = Path(schema_path)
        if not self.schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")
        
        with open(self.schema_path, 'r', encoding='utf-8') as f:
            self.schema = json.load(f)
        
        self.capability_keywords = {
            'file': ['read', 'write', 'file', 'path', 'directory', 'folder'],
            'network': ['http', 'api', 'request', 'url', 'web', 'download', 'upload'],
            'data': ['parse', 'json', 'csv', 'xml', 'process', 'transform', 'validate'],
            'text': ['text', 'string', 'word', 'character', 'count', 'analyze', 'process'],
            'math': ['calculate', 'compute', 'math', 'number', 'statistic', 'average'],
            'database': ['database', 'db', 'sql', 'query', 'connection', 'table', 'pool'],
            'ml': ['machine learning', 'model', 'predict', 'train', 'inference', 'ai']
        }

        # 统一初始化输出目录（无论是否启用LLM）
        self.output_dir = Path(os.getenv("DEFAULT_OUTPUT_DIR", "./capunits"))
        self.output_dir.mkdir(exist_ok=True)

        # LLM阶段初始化
        self.use_llm_optimize = use_llm_optimize
        if self.use_llm_optimize:
            if not OPENAI_AVAILABLE:
                raise ImportError("请安装openai库：pip install openai")
            
            # 从环境变量读取LLM配置
            self.api_key = os.getenv("OPENAI_API_KEY")
            if not self.api_key:
                raise ValueError("未设置OPENAI_API_KEY环境变量")
            
            self.model = os.getenv("OPENAI_MODEL", "qwen-plus")
            self.base_url = os.getenv(
                "OPENAI_API_BASE",
                "https://dashscope.aliyuncs.com/compatible-mode/v1"
            )

            # 初始化LLM客户端（带超时配置）
            self.client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url if self.base_url else None,
                timeout=httpx.Timeout(
                    300.0,      # 总体超时：5分钟
                    read=240.0, # 读取超时：4分钟（模型思考+输出）
                    write=10.0, # 写入超时：10秒
                    connect=10.0, # 连接超时：10秒
                )
            )
    
    def extract_capability_type(self, description: str) -> str:
        """【规则阶段】从自然语言描述中提取能力类型"""
        desc_lower = description.lower()
        
        if any(word in desc_lower for word in self.capability_keywords['file']):
            return 'file'
        elif any(word in desc_lower for word in self.capability_keywords['network']):
            return 'network'
        elif any(word in desc_lower for word in self.capability_keywords['data']):
            return 'data'
        elif any(word in desc_lower for word in self.capability_keywords['text']):
            return 'text'
        elif any(word in desc_lower for word in self.capability_keywords['math']):
            return 'math'
        elif any(word in desc_lower for word in self.capability_keywords['database']):
            return 'database'
        elif any(word in desc_lower for word in self.capability_keywords['ml']):
            return 'ml'
        else:
            return 'general'
    
    def generate_interface_from_description(self, description: str, cap_name: str) -> Dict[str, Any]:
        """【规则阶段】生成基础接口规范"""
        desc_lower = description.lower()
        methods = []
        properties = []
        
        # 提取潜在方法
        method_patterns = [
            r'(?:can|able to|supports?|provides?)\s+([^.,;]+)',
            r'(?:has|includes?)\s+methods?\s+for\s+([^.,;]+)',
            r'([^.,;]+)\s+(?:functionality|capability)'
        ]
        
        detected_methods = []
        for pattern in method_patterns:
            matches = re.findall(pattern, description, re.IGNORECASE)
            for match in matches:
                parts = re.split(r',|\s+and\s+|\s+or\s+', match.strip())
                detected_methods.extend([p.strip() for p in parts if p.strip()])
        
        # 兜底方法生成
        if not detected_methods:
            if 'file' in desc_lower or 'read' in desc_lower or 'write' in desc_lower:
                detected_methods = ['read', 'write']
                if 'count' in desc_lower or 'statistic' in desc_lower:
                    detected_methods.append('count_words')
            elif 'api' in desc_lower or 'request' in desc_lower:
                detected_methods = ['get', 'post']
            elif 'parse' in desc_lower:
                detected_methods = ['parse']
            elif 'database' in desc_lower or 'db' in desc_lower or 'pool' in desc_lower:
                detected_methods = ['get_connection', 'release_connection', 'reconnect']
            else:
                detected_methods = ['process']
        
        # 生成方法规范
        for method_name in detected_methods:
            if 'read' in method_name.lower():
                methods.append(self._create_read_method())
            elif 'write' in method_name.lower():
                methods.append(self._create_write_method())
            elif 'count' in method_name.lower() or 'statistic' in method_name.lower():
                methods.append(self._create_count_method())
            elif 'parse' in method_name.lower():
                methods.append(self._create_parse_method())
            elif method_name.lower() in ['get', 'fetch']:
                methods.append(self._create_get_method())
            elif method_name.lower() in ['post', 'send']:
                methods.append(self._create_post_method())
            elif 'get_connection' in method_name.lower():
                methods.append(self._create_get_connection_method())
            elif 'release_connection' in method_name.lower():
                methods.append(self._create_release_connection_method())
            elif 'reconnect' in method_name.lower():
                methods.append(self._create_reconnect_method())
            else:
                methods.append(self._create_generic_method(method_name))
        
        # 添加构造方法
        methods.insert(0, self._create_constructor_method(cap_name))
        
        # 添加属性
        if 'file' in desc_lower or 'path' in desc_lower:
            properties.append({
                "name": "path",
                "type": "pathlib.Path",
                "description": "文件路径（只读）",
                "readonly": True
            })
        # 新增：网络/API相关属性
        if 'api' in desc_lower or 'url' in desc_lower or 'http' in desc_lower:
            properties.append({
                "name": "base_url",
                "type": "str",
                "description": "API基础地址",
                "readonly": False
            })
            properties.append({
                "name": "api_key",
                "type": "str",
                "description": "API认证密钥",
                "readonly": False
            })
        # 新增：数据库连接池相关属性
        if 'database' in desc_lower or 'db' in desc_lower or 'pool' in desc_lower:
            properties.extend([
                {
                    "name": "max_connections",
                    "type": "int",
                    "description": "连接池最大连接数",
                    "readonly": False,
                    "default": 10
                },
                {
                    "name": "min_idle_connections",
                    "type": "int",
                    "description": "最小空闲连接数",
                    "readonly": False,
                    "default": 2
                },
                {
                    "name": "reconnect_attempts",
                    "type": "int",
                    "description": "自动重连尝试次数",
                    "readonly": False,
                    "default": 3
                },
                {
                    "name": "connection_timeout",
                    "type": "int",
                    "description": "连接超时时间（秒）",
                    "readonly": False,
                    "default": 30
                }
            ])
        
        return {
            "class_name": cap_name,
            "doc": description,
            "methods": methods,
            "properties": properties
        }
    
    def _create_constructor_method(self, cap_name: str) -> Dict[str, Any]:
        """创建构造方法规范"""
        return {
            "name": "__init__",
            "description": f"初始化{cap_name}",
            "parameters": [
                {
                    "name": "config",
                    "type": "dict",
                    "description": "配置参数",
                    "required": False,
                    "default": "{}"
                }
            ],
            "returns": {"type": "None"},
            "raises": []
        }
    
    def _create_read_method(self) -> Dict[str, Any]:
        """创建读取方法规范"""
        return {
            "name": "read",
            "description": "读取数据",
            "parameters": [
                {
                    "name": "source",
                    "type": "str",
                    "description": "数据源路径或标识符",
                    "required": True
                },
                {
                    "name": "encoding",
                    "type": "str",
                    "description": "编码格式",
                    "required": False,
                    "default": "utf-8"
                }
            ],
            "returns": {"type": "str", "description": "读取的数据内容"},
            "raises": [
                {"exception": "FileNotFoundError", "description": "数据源不存在"},
                {"exception": "PermissionError", "description": "权限不足"}
            ]
        }
    
    def _create_write_method(self) -> Dict[str, Any]:
        """创建写入方法规范"""
        return {
            "name": "write",
            "description": "写入数据",
            "parameters": [
                {
                    "name": "content",
                    "type": "str",
                    "description": "要写入的内容",
                    "required": True
                },
                {
                    "name": "destination",
                    "type": "str",
                    "description": "目标路径",
                    "required": True
                },
                {
                    "name": "encoding",
                    "type": "str",
                    "description": "编码格式",
                    "required": False,
                    "default": "utf-8"
                }
            ],
            "returns": {"type": "int", "description": "写入的字节数"},
            "raises": [
                {"exception": "PermissionError", "description": "权限不足"},
                {"exception": "OSError", "description": "写入失败"}
            ]
        }
    
    def _create_count_method(self) -> Dict[str, Any]:
        """创建统计方法规范"""
        return {
            "name": "count_words",
            "description": "统计单词数量",
            "parameters": [],
            "returns": {"type": "int", "description": "单词数量"},
            "raises": [
                {"exception": "FileNotFoundError", "description": "文件不存在"}
            ]
        }
    
    def _create_parse_method(self) -> Dict[str, Any]:
        """创建解析方法规范"""
        return {
            "name": "parse",
            "description": "解析数据",
            "parameters": [
                {
                    "name": "data",
                    "type": "str",
                    "description": "要解析的数据",
                    "required": True
                }
            ],
            "returns": {"type": "dict", "description": "解析后的结构化数据"},
            "raises": [
                {"exception": "ValueError", "description": "数据格式无效"}
            ]
        }
    
    def _create_get_method(self) -> Dict[str, Any]:
        """创建GET请求方法规范"""
        return {
            "name": "get",
            "description": "发送GET请求",
            "parameters": [
                {
                    "name": "url",
                    "type": "str",
                    "description": "请求URL",
                    "required": True
                },
                {
                    "name": "headers",
                    "type": "dict",
                    "description": "请求头",
                    "required": False,
                    "default": "{}"
                },
                {
                    "name": "params",
                    "type": "dict",
                    "description": "URL查询参数",
                    "required": False,
                    "default": "{}"
                }
            ],
            "returns": {"type": "dict", "description": "响应数据"},
            "raises": [
                {"exception": "ConnectionError", "description": "连接失败"},
                {"exception": "TimeoutError", "description": "请求超时"},
                {"exception": "HTTPError", "description": "HTTP请求失败（非200状态码）"}
            ]
        }
    
    def _create_post_method(self) -> Dict[str, Any]:
        """创建POST请求方法规范"""
        return {
            "name": "post",
            "description": "发送POST请求",
            "parameters": [
                {
                    "name": "url",
                    "type": "str",
                    "description": "请求URL",
                    "required": True
                },
                {
                    "name": "data",
                    "type": "dict",
                    "description": "请求数据",
                    "required": True
                },
                {
                    "name": "headers",
                    "type": "dict",
                    "description": "请求头",
                    "required": False,
                    "default": "{}"
                }
            ],
            "returns": {"type": "dict", "description": "响应数据"},
            "raises": [
                {"exception": "ConnectionError", "description": "连接失败"},
                {"exception": "TimeoutError", "description": "请求超时"},
                {"exception": "HTTPError", "description": "HTTP请求失败（非200状态码）"}
            ]
        }
    
    def _create_get_connection_method(self) -> Dict[str, Any]:
        """创建获取数据库连接方法规范"""
        return {
            "name": "get_connection",
            "description": "从连接池获取数据库连接",
            "parameters": [
                {
                    "name": "timeout",
                    "type": "int",
                    "description": "获取连接超时时间（秒）",
                    "required": False,
                    "default": 5
                }
            ],
            "returns": {"type": "object", "description": "数据库连接对象"},
            "raises": [
                {"exception": "TimeoutError", "description": "获取连接超时"},
                {"exception": "ConnectionError", "description": "数据库连接失败"},
                {"exception": "PoolExhaustedError", "description": "连接池已耗尽"}
            ]
        }
    
    def _create_release_connection_method(self) -> Dict[str, Any]:
        """创建释放数据库连接方法规范"""
        return {
            "name": "release_connection",
            "description": "释放数据库连接回连接池",
            "parameters": [
                {
                    "name": "conn",
                    "type": "object",
                    "description": "数据库连接对象",
                    "required": True
                },
                {
                    "name": "is_broken",
                    "type": "bool",
                    "description": "连接是否已损坏",
                    "required": False,
                    "default": False
                }
            ],
            "returns": {"type": "None"},
            "raises": [
                {"exception": "ValueError", "description": "无效的连接对象"},
                {"exception": "PoolError", "description": "连接池操作失败"}
            ]
        }
    
    def _create_reconnect_method(self) -> Dict[str, Any]:
        """创建数据库自动重连方法规范"""
        return {
            "name": "reconnect",
            "description": "数据库连接自动重连",
            "parameters": [
                {
                    "name": "conn",
                    "type": "object",
                    "description": "失效的数据库连接对象",
                    "required": True
                },
                {
                    "name": "attempts",
                    "type": "int",
                    "description": "重连尝试次数",
                    "required": False,
                    "default": 3
                }
            ],
            "returns": {"type": "object", "description": "新的数据库连接对象"},
            "raises": [
                {"exception": "ConnectionError", "description": "重连失败"},
                {"exception": "TimeoutError", "description": "重连超时"},
                {"exception": "AuthenticationError", "description": "数据库认证失败"}
            ]
        }
    
    def _create_generic_method(self, method_name: str) -> Dict[str, Any]:
        """创建通用方法规范"""
        return {
            "name": method_name,
            "description": f"{method_name}操作",
            "parameters": [
                {
                    "name": "input_data",
                    "type": "Any",
                    "description": "输入数据",
                    "required": True
                }
            ],
            "returns": {"type": "Any", "description": "处理结果"},
            "raises": [
                {"exception": "ValueError", "description": "输入数据无效"}
            ]
        }
    
    def infer_dependencies(self, description: str, capability_type: str) -> Dict[str, List[str]]:
        """【规则阶段】推断依赖"""
        built_in_deps = ["typing"]
        dependencies = []
        
        desc_lower = description.lower()
        
        if capability_type == 'file':
            built_in_deps.extend(["pathlib", "os"])
            if 'json' in desc_lower:
                built_in_deps.append("json")
            if 'csv' in desc_lower:
                built_in_deps.append("csv")
                
        elif capability_type == 'network':
            dependencies.append("requests>=2.31.0")
            built_in_deps.extend(["urllib", "json", "http"])
            # 天气API相关依赖
            if 'weather' in desc_lower or '天气' in desc_lower:
                dependencies.append("python-dotenv>=1.0.0")
                
        elif capability_type == 'data':
            if 'json' in desc_lower:
                built_in_deps.append("json")
            if 'csv' in desc_lower:
                built_in_deps.append("csv")
            if 'xml' in desc_lower:
                dependencies.append("lxml>=4.6.0")
                
        elif capability_type == 'database':
            built_in_deps.extend(["sqlite3", "time"])
            # 连接池通用依赖
            dependencies.append("DBUtils>=3.0.0")
            # 数据库类型特定依赖
            if 'mysql' in desc_lower:
                dependencies.append("mysql-connector-python>=8.0.0")
                dependencies.append("PyMySQL>=1.0.0")
            if 'postgresql' in desc_lower or 'postgres' in desc_lower:
                dependencies.append("psycopg2-binary>=2.9.0")
            # 连接池管理依赖
            if 'pool' in desc_lower:
                dependencies.append("sqlalchemy>=2.0.0")
                
        elif capability_type == 'ml':
            dependencies.extend(["scikit-learn>=1.0.0", "numpy>=1.21.0"])
            
        return {
            "built_in_deps": list(set(built_in_deps)),
            "dependencies": dependencies
        }
    
    def _generate_cap_name(self, description: str) -> str:
        """生成能力单元名称（修复：确保符合大驼峰命名规范）"""
        # 预处理：替换特殊词汇（MySQL/PostgreSQL等）为规范写法
        desc_clean = description.lower()
        desc_clean = desc_clean.replace('mysql', 'Mysql')
        desc_clean = desc_clean.replace('postgresql', 'Postgresql')
        desc_clean = desc_clean.replace('db', 'Db')
        desc_clean = desc_clean.replace('sql', 'Sql')
        desc_clean = desc_clean.replace('pool', 'Pool')
        
        # 提取有意义的单词
        words = re.findall(r'\b\w+\b', desc_clean)
        suffixes = ['Processor', 'Handler', 'Manager', 'Client', 'Service', 'Tool']
        
        meaningful_words = []
        stop_words = ['the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', '支持', '自动', '和']
        
        for word in words:
            # 过滤停用词和过短单词
            if len(word) > 1 and word not in stop_words:
                # 保持已经大写的专业词汇（如Mysql/Postgresql）
                if word.islower():
                    meaningful_words.append(word.capitalize())
                else:
                    meaningful_words.append(word)
        
        # 兜底：如果没有有意义的单词
        if not meaningful_words:
            meaningful_words = ['Database', 'Manager']
        
        # 选择合适的后缀
        if any(word.lower() in desc_clean for word in ['process', 'handle', 'manage']):
            suffix = 'Manager'
        elif any(word.lower() in desc_clean for word in ['api', 'client', 'service']):
            suffix = 'Client'
        elif any(word.lower() in desc_clean for word in ['file', 'data', 'info']):
            suffix = 'Handler'
        elif any(word.lower() in desc_clean for word in ['database', 'db', 'sql', 'pool']):
            suffix = 'Manager'
        else:
            suffix = 'Tool'
        
        # 生成基础名称（取前2-3个有意义的单词）
        base_name = ''.join(meaningful_words[:3])
        cap_name = base_name + suffix
        
        # 强制清理：只保留字母数字，确保大写开头
        cap_name = re.sub(r'[^a-zA-Z0-9]', '', cap_name)
        # 确保首字母大写
        if cap_name and not cap_name[0].isupper():
            cap_name = cap_name[0].upper() + cap_name[1:]
        # 兜底：如果为空则使用默认名称
        if not cap_name:
            cap_name = 'DatabasePoolManager'
        
        return cap_name
    
    def _generate_examples(self, cap_name: str, methods: List[Dict]) -> List[Dict]:
        """生成使用示例（新增：数据库连接池示例）"""
        if not methods:
            return [{"description": "基本使用示例", "code": f"# 使用 {cap_name}\npass"}]
        
        main_method = None
        for method in methods:
            if method["name"] != "__init__":
                main_method = method
                break
        
        if main_method:
            method_name = main_method["name"]
            params = main_method.get("parameters", [])
            method_params = ""
            
            if params:
                param_values = []
                for param in params:
                    if param.get("example_value"):
                        param_values.append(repr(param["example_value"]))
                    elif param.get("default") is not None:
                        param_values.append(repr(param["default"]))
                    else:
                        # 数据库连接池参数示例
                        if param["name"] == "timeout" and "database" in cap_name.lower():
                            param_values.append("5")
                        elif param["name"] == "conn" and "database" in cap_name.lower():
                            param_values.append("conn")
                        elif param["name"] == "url" and "weather" in cap_name.lower():
                            param_values.append("'https://api.weatherapi.com/v1/current.json'")
                        elif param["name"] == "params" and "weather" in cap_name.lower():
                            param_values.append("{'key': 'your_api_key', 'q': 'Beijing'}")
                        elif param["name"] == "headers":
                            param_values.append("{'Content-Type': 'application/json'}")
                        else:
                            param_values.append("...")
                method_params = ", ".join(param_values)
            
            # 数据库连接池专属示例
            if "database" in cap_name.lower() and "pool" in cap_name.lower():
                code = f"""# 初始化数据库连接池管理器
config = {{
    'max_connections': 10,
    'min_idle_connections': 2,
    'reconnect_attempts': 3,
    'mysql': {{
        'host': 'localhost',
        'port': 3306,
        'user': 'root',
        'password': 'your_password',
        'database': 'test_db'
    }},
    'postgresql': {{
        'host': 'localhost',
        'port': 5432,
        'user': 'postgres',
        'password': 'your_password',
        'database': 'test_db'
    }}
}}
{cap_name.lower()} = {cap_name}(config=config)

# 从连接池获取连接
conn = {cap_name.lower()}.get_connection(timeout=5)

# 使用连接执行查询
# cursor = conn.cursor()
# cursor.execute("SELECT * FROM users LIMIT 10")
# results = cursor.fetchall()

# 释放连接回池
{cap_name.lower()}.release_connection(conn)

# 自动重连示例
# broken_conn = ... # 失效的连接
# new_conn = {cap_name.lower()}.reconnect(broken_conn, attempts=3)
"""
            # 天气API示例
            elif "weather" in cap_name.lower() and method_name == "get":
                code = f"""# 初始化天气API客户端
{cap_name.lower()} = {cap_name}(config={{'base_url': 'https://api.weatherapi.com/v1'}})

# 调用GET方法获取北京当前天气
params = {{'key': 'your_weather_api_key', 'q': 'Beijing', 'aqi': 'no'}}
result = {cap_name.lower()}.{method_name}('https://api.weatherapi.com/v1/current.json', params=params)

# 解析天气结果
print(f"当前温度：{{result['current']['temp_c']}}°C")
print(f"天气状况：{{result['current']['condition']['text']}}")
"""
            else:
                code = f'{cap_name.lower()} = {cap_name}()\nresult = {cap_name.lower()}.{method_name}({method_params})'
            return [{"description": "基本使用示例", "code": code}]
        else:
            return [{"description": "基本使用示例", "code": f'{cap_name.lower()} = {cap_name}()'}]
    
    def _generate_tests(self, methods: List[Dict]) -> List[str]:
        """生成测试用例描述（新增：数据库连接池测试）"""
        tests = ["测试正常功能流程"]
        
        for method in methods:
            if method["name"] != "__init__":
                tests.append(f"测试{method['name']}方法的正常情况")
                if method.get("raises"):
                    tests.append(f"测试{method['name']}方法的异常情况")
        
        # 数据库连接池专属测试
        if any(m["name"] in ["get_connection", "release_connection", "reconnect"] for m in methods):
            tests.extend([
                "测试连接池最大连接数限制",
                "测试连接空闲超时自动回收",
                "测试断连后自动重连功能",
                "测试不同数据库类型（MySQL/PostgreSQL）兼容性"
            ])
        else:
            tests.extend([
                "测试边界条件和错误输入",
                "测试性能和资源使用"
            ])
        
        return tests[:5]
    
    def _llm_optimize_capunit(self, raw_capunit: Dict[str, Any], description: str) -> Dict[str, Any]:
        """【LLM阶段】优化CapUnit数据"""
        print(f"🤖 调用LLM优化CapUnit内容（模型：{self.model}）...")
        
        # 构造优化提示词（新增：强制类名规范）
        prompt = f"""
你是一位资深的Python架构师和CapUnit领域专家，需要优化以下CapUnit配置：
1. 核心要求：
   - 保持结构完全符合CapUnit Schema，仅优化内容的专业性、准确性、实用性
   - code_standards.error_handling字段只能取值：'basic' 或 'detailed'，禁止使用其他值
   - interface.class_name必须符合大驼峰命名法：首字母大写，仅包含字母数字（^[A-Z][a-zA-Z0-9]*$）
2. 优化方向：
   - description/long_description：更精准的领域化描述，符合工业级能力单元定义
   - interface.methods：补充更专业的参数、返回值、异常说明，完善方法描述
   - properties：补充领域相关的属性定义（如有）
   - dependencies：补充更精准的依赖版本和缺失的核心依赖
   - examples：生成可直接运行的、符合最佳实践的示例代码
   - tests：生成更全面的、可落地的测试用例
   - code_standards：根据领域特性调整更合理的标准（如覆盖率、错误处理级别）
3. 约束：
   - 严格保持原始JSON结构，不要新增/删除字段
   - 优化后的内容要匹配用户原始描述：{description}
   - 所有中文描述要专业、简洁、符合工业级文档规范
   - 仅返回优化后的CapUnit JSON，不要其他任何说明文字

原始CapUnit数据：
{json.dumps(raw_capunit, ensure_ascii=False, indent=2)}
        """

        # 调用LLM
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "你是CapUnit优化专家，输出格式为纯JSON，code_standards.error_handling只能是'basic'或'detailed'，interface.class_name必须符合大驼峰命名法（首字母大写，仅字母数字）"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1,  # 低随机性，保证稳定性
            max_tokens=4000,
            timeout=300.0
        )

        # 解析LLM返回结果
        try:
            optimized_capunit = json.loads(response.choices[0].message.content.strip())
            
            # 二次校验并修复error_handling字段
            if 'code_standards' in optimized_capunit and 'error_handling' in optimized_capunit['code_standards']:
                eh_value = optimized_capunit['code_standards']['error_handling']
                if eh_value not in ['basic', 'detailed']:
                    if any(word in description.lower() for word in ['api', 'network', 'http', 'database', 'db', 'pool']):
                        optimized_capunit['code_standards']['error_handling'] = 'detailed'
                    else:
                        optimized_capunit['code_standards']['error_handling'] = 'basic'
                    print(f"⚠️ LLM返回的error_handling值无效({eh_value})，已自动修复为：{optimized_capunit['code_standards']['error_handling']}")
            
            # 二次校验并修复类名
            if 'interface' in optimized_capunit and 'class_name' in optimized_capunit['interface']:
                class_name = optimized_capunit['interface']['class_name']
                # 验证类名是否符合规范
                if not re.match(r'^[A-Z][a-zA-Z0-9]*$', class_name):
                    # 使用规则阶段的方法重新生成合规的类名
                    fixed_class_name = self._generate_cap_name(description)
                    optimized_capunit['interface']['class_name'] = fixed_class_name
                    print(f"⚠️ LLM返回的类名({class_name})不符合规范，已自动修复为：{fixed_class_name}")
                    # 同步修复name字段
                    optimized_capunit['name'] = fixed_class_name
            
            return optimized_capunit
        except json.JSONDecodeError as e:
            print(f"⚠️ LLM返回格式异常，使用原始数据：{e}")
            return raw_capunit
    
    def validate_capunit(self, capunit_data: Dict[str, Any]) -> bool:
        """验证CapUnit数据"""
        if not JSONSCHEMA_AVAILABLE:
            print("Warning: jsonschema not installed. Skipping validation.")
            return True
        
        try:
            jsonschema.validate(instance=capunit_data, schema=self.schema)
            return True
        except jsonschema.ValidationError as e:
            error_msg = (
                f"❌ CapUnit validation failed:\n"
                f"Error: {e.message}\n"
                f"Path: {'.'.join(map(str, e.path))}"
            )
            raise ValueError(error_msg)
    
    def save_capunit(self, capunit_data: Dict[str, Any], output_path: Optional[str] = None) -> str:
        """保存CapUnit文件到capunits目录"""
        # 优先使用指定路径，否则自动生成
        if output_path is None:
            output_filename = f"{capunit_data['name']}.capunit"
            output_path = self.output_dir / output_filename
        else:
            output_path = Path(output_path)
        
        # 确保目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 保存YAML文件
        with open(output_path, 'w', encoding='utf-8') as f:
            yaml.dump(
                capunit_data,
                f,
                allow_unicode=True,
                default_flow_style=False,
                indent=2,
                sort_keys=False,
                width=float("inf")
            )
        
        return str(output_path)
    
    def generate_capunit_from_description(
        self, 
        description: str, 
        cap_name: Optional[str] = None,
        author: str = "User <user@example.com>",
        license: str = "MIT"
    ) -> Dict[str, Any]:
        """
        双阶段生成CapUnit：
        1. 规则生成基础数据
        2. LLM优化内容质量
        """
        # 阶段1：规则生成基础CapUnit
        print(f"🧠 规则阶段 - 分析能力描述：{description[:50]}...")
        if cap_name is None:
            cap_name = self._generate_cap_name(description)
        
        cap_type = self.extract_capability_type(description)
        interface = self.generate_interface_from_description(description, cap_name)
        deps = self.infer_dependencies(description, cap_type)
        
        has_file_ops = any(word in description.lower() for word in ['file', 'read', 'write'])
        has_network_ops = any(word in description.lower() for word in ['api', 'http', 'request', 'web'])
        has_database_ops = any(word in description.lower() for word in ['database', 'db', 'sql', 'pool'])
        
        code_standards = {
            "pep8": True,
            "typing": True,
            "logging": has_file_ops or has_network_ops or has_database_ops,
            "error_handling": "detailed" if (has_file_ops or has_network_ops or has_database_ops) else "basic",
            "coverage": 95 if has_database_ops else (90 if (has_file_ops or has_network_ops) else 80)
        }
        
        examples = self._generate_examples(cap_name, interface["methods"])
        tests = self._generate_tests(interface["methods"])
        
        today = datetime.now().strftime("%Y-%m-%d")
        raw_capunit = {
            "name": cap_name,
            "version": "1.0.0",
            "python_version": ">=3.8,<3.14",
            "description": description[:100] if len(description) > 100 else description,
            "long_description": description,
            "status": "planning",
            "author": author,
            "created": today,
            "updated": today,
            "license": license,
            "built_in_deps": deps["built_in_deps"],
            "dependencies": deps["dependencies"],
            "dev_dependencies": ["pytest>=7.0.0", "pytest-cov>=4.0.0"],
            "code_standards": code_standards,
            "changelog": [
                {
                    "version": "1.0.0",
                    "date": today,
                    "changes": "初始版本"
                }
            ],
            "interface": interface,
            "examples": examples,
            "tests": tests
        }
        
        # 阶段2：LLM优化（可选）
        if self.use_llm_optimize:
            optimized_capunit = self._llm_optimize_capunit(raw_capunit, description)
            # 验证优化后的数据
            self.validate_capunit(optimized_capunit)
            return optimized_capunit
        else:
            # 验证原始数据
            self.validate_capunit(raw_capunit)
            return raw_capunit
    
    def generate_and_save(
        self, 
        description: str, 
        output_path: Optional[str] = None,
        cap_name: Optional[str] = None,
        author: str = "User <user@example.com>",
        license: str = "MIT"
    ) -> str:
        """生成并保存CapUnit文件"""
        # 生成CapUnit数据（规则+LLM双阶段）
        capunit_data = self.generate_capunit_from_description(
            description=description,
            cap_name=cap_name,
            author=author,
            license=license
        )
        
        # 验证数据
        print("🔍 验证CapUnit Schema合规性...")
        if self.validate_capunit(capunit_data):
            print("✅ 验证通过！")
        
        # 保存文件
        saved_path = self.save_capunit(capunit_data, output_path)
        print(f"💾 CapUnit文件已保存到: {saved_path}")
        
        return saved_path


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(
        description="CapUnit生成器 - 规则+LLM双阶段生成工业级CapUnit文件"
    )
    parser.add_argument(
        "description",
        help="能力单元的自然语言描述"
    )
    parser.add_argument(
        "--name",
        "-n",
        help="能力单元名称（自动生成如果未指定）"
    )
    parser.add_argument(
        "--output",
        "-o",
        help="输出文件路径（默认：capunits/<name>.capunit）"
    )
    parser.add_argument(
        "--author",
        "-a",
        default="User <user@example.com>",
        help="作者信息"
    )
    parser.add_argument(
        "--license",
        "-l",
        default="MIT",
        help="许可证类型"
    )
    parser.add_argument(
        "--schema",
        "-s",
        default="./metadata/capunit_schema.json",
        help="CapUnit Schema文件路径"
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="禁用LLM优化阶段，仅使用规则生成"
    )
    
    args = parser.parse_args()
    
    try:
        # 初始化生成器
        generator = SmartCapUnitGenerator(
            schema_path=args.schema,
            use_llm_optimize=not args.no_llm
        )
        
        # 生成并保存
        output_file = generator.generate_and_save(
            description=args.description,
            output_path=args.output,
            cap_name=args.name,
            author=args.author,
            license=args.license
        )
        
        print(f"\n🎉 成功生成CapUnit文件：{output_file}")
        print(f"📋 能力单元名称：{Path(output_file).stem}")
        
    except Exception as e:
        print(f"❌ 错误：{e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()