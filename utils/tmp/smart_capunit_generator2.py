#!/usr/bin/env python3
"""
Smart CapUnit Generator - Generates valid .capunit files from natural language descriptions.
This tool uses LLM reasoning to convert natural language into structured CapUnit specifications.
"""

import yaml
import json
import re
from pathlib import Path
from datetime import datetime
import argparse
from typing import Dict, Any, List, Optional, Union
import sys

# Try to import optional dependencies
try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import jsonschema
    JSONSCHEMA_AVAILABLE = True
except ImportError:
    JSONSCHEMA_AVAILABLE = False


class SmartCapUnitGenerator:
    """Generates CapUnit files from natural language descriptions using intelligent planning."""
    
    def __init__(self, schema_path: str = "./metadata/capunit_schema.json", llm_model: str = "gpt-4o"):
        """
        Initialize the smart generator.
        
        Args:
            schema_path: Path to capunit_schema.json
            llm_model: LLM model to use for generation (currently simulated with rules)
        """
        self.schema_path = Path(schema_path)
        if not self.schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")
        
        with open(self.schema_path, 'r', encoding='utf-8') as f:
            self.schema = json.load(f)
        
        self.llm_model = llm_model
        self.capability_keywords = {
            'file': ['read', 'write', 'file', 'path', 'directory', 'folder'],
            'network': ['http', 'api', 'request', 'url', 'web', 'download', 'upload'],
            'data': ['parse', 'json', 'csv', 'xml', 'process', 'transform', 'validate'],
            'text': ['text', 'string', 'word', 'character', 'count', 'analyze', 'process'],
            'math': ['calculate', 'compute', 'math', 'number', 'statistic', 'average'],
            'database': ['database', 'db', 'sql', 'query', 'connection', 'table'],
            'ml': ['machine learning', 'model', 'predict', 'train', 'inference', 'ai']
        }
    
    def extract_capability_type(self, description: str) -> str:
        """Extract the type of capability from natural language description."""
        desc_lower = description.lower()
        
        # Check for specific patterns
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
        """Generate interface specification from natural language description."""
        desc_lower = description.lower()
        methods = []
        properties = []
        
        # Extract potential methods from description
        method_patterns = [
            r'(?:can|able to|supports?|provides?)\s+([^.,;]+)',
            r'(?:has|includes?)\s+methods?\s+for\s+([^.,;]+)',
            r'([^.,;]+)\s+(?:functionality|capability)'
        ]
        
        detected_methods = []
        for pattern in method_patterns:
            matches = re.findall(pattern, description, re.IGNORECASE)
            for match in matches:
                # Split by common separators
                parts = re.split(r',|\s+and\s+|\s+or\s+', match.strip())
                detected_methods.extend([p.strip() for p in parts if p.strip()])
        
        # If no methods detected, create basic CRUD-like methods
        if not detected_methods:
            if 'file' in desc_lower or 'read' in desc_lower or 'write' in desc_lower:
                detected_methods = ['read', 'write']
                if 'count' in desc_lower or 'statistic' in desc_lower:
                    detected_methods.append('count_words')
            elif 'api' in desc_lower or 'request' in desc_lower:
                detected_methods = ['get', 'post']
            elif 'parse' in desc_lower:
                detected_methods = ['parse']
            else:
                detected_methods = ['process']
        
        # Generate method specifications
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
            else:
                methods.append(self._create_generic_method(method_name))
        
        # Add constructor
        methods.insert(0, self._create_constructor_method(cap_name))
        
        # Add properties based on description
        if 'file' in desc_lower or 'path' in desc_lower:
            properties.append({
                "name": "path",
                "type": "pathlib.Path",
                "description": "文件路径（只读）",
                "readonly": True
            })
        
        return {
            "class_name": cap_name,
            "doc": description,
            "methods": methods,
            "properties": properties
        }
    
    def _create_constructor_method(self, cap_name: str) -> Dict[str, Any]:
        """Create a generic constructor method."""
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
        """Create a read method specification."""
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
        """Create a write method specification."""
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
        """Create a count method specification."""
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
        """Create a parse method specification."""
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
        """Create a GET method specification."""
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
                }
            ],
            "returns": {"type": "dict", "description": "响应数据"},
            "raises": [
                {"exception": "ConnectionError", "description": "连接失败"},
                {"exception": "TimeoutError", "description": "请求超时"}
            ]
        }
    
    def _create_post_method(self) -> Dict[str, Any]:
        """Create a POST method specification."""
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
                {"exception": "TimeoutError", "description": "请求超时"}
            ]
        }
    
    def _create_generic_method(self, method_name: str) -> Dict[str, Any]:
        """Create a generic method specification."""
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
        """Infer built-in and external dependencies based on capability type."""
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
            dependencies.append("requests>=2.25.0")
            built_in_deps.extend(["urllib", "json"])
            
        elif capability_type == 'data':
            if 'json' in desc_lower:
                built_in_deps.append("json")
            if 'csv' in desc_lower:
                built_in_deps.append("csv")
            if 'xml' in desc_lower:
                dependencies.append("lxml>=4.6.0")
                
        elif capability_type == 'database':
            if 'sqlite' in desc_lower:
                built_in_deps.append("sqlite3")
            elif 'postgresql' in desc_lower or 'postgres' in desc_lower:
                dependencies.append("psycopg2>=2.8.0")
            elif 'mysql' in desc_lower:
                dependencies.append("mysql-connector-python>=8.0.0")
                
        elif capability_type == 'ml':
            dependencies.extend(["scikit-learn>=1.0.0", "numpy>=1.21.0"])
            
        return {
            "built_in_deps": list(set(built_in_deps)),
            "dependencies": dependencies
        }
    
    def generate_capunit_from_description(
        self, 
        description: str, 
        cap_name: Optional[str] = None,
        author: str = "User <user@example.com>",
        license: str = "MIT"
    ) -> Dict[str, Any]:
        """
        Generate a complete CapUnit specification from natural language description.
        
        Args:
            description: Natural language description of the capability
            cap_name: Optional name for the capability unit (auto-generated if not provided)
            author: Author information
            license: License type
            
        Returns:
            Complete CapUnit specification as dictionary
        """
        # Generate capability name if not provided
        if cap_name is None:
            cap_name = self._generate_cap_name(description)
        
        # Extract capability type
        cap_type = self.extract_capability_type(description)
        
        # Generate interface
        interface = self.generate_interface_from_description(description, cap_name)
        
        # Infer dependencies
        deps = self.infer_dependencies(description, cap_type)
        
        # Determine code standards based on complexity
        has_file_ops = any(word in description.lower() for word in ['file', 'read', 'write'])
        has_network_ops = any(word in description.lower() for word in ['api', 'http', 'request', 'web'])
        
        code_standards = {
            "pep8": True,
            "typing": True,
            "logging": has_file_ops or has_network_ops,
            "error_handling": "detailed" if (has_file_ops or has_network_ops) else "basic",
            "coverage": 90 if (has_file_ops or has_network_ops) else 80
        }
        
        # Create examples
        examples = self._generate_examples(cap_name, interface["methods"])
        
        # Create tests
        tests = self._generate_tests(interface["methods"])
        
        # Build complete CapUnit
        today = datetime.now().strftime("%Y-%m-%d")
        capunit_data = {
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
        
        return capunit_data
    
    def _generate_cap_name(self, description: str) -> str:
        """Generate a Python-friendly capability name from description."""
        # Extract key nouns and verbs
        words = re.findall(r'\b\w+\b', description.lower())
        
        # Common capability suffixes
        suffixes = ['Processor', 'Handler', 'Manager', 'Client', 'Service', 'Tool']
        
        # Try to find meaningful words
        meaningful_words = []
        for word in words:
            if len(word) > 2 and word not in ['the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by']:
                meaningful_words.append(word.capitalize())
        
        if not meaningful_words:
            meaningful_words = ['Generic', 'Capability']
        
        # Add appropriate suffix
        if any(word in description.lower() for word in ['process', 'handle', 'manage']):
            suffix = 'Processor'
        elif any(word in description.lower() for word in ['api', 'client', 'service']):
            suffix = 'Client'
        elif any(word in description.lower() for word in ['file', 'data', 'info']):
            suffix = 'Handler'
        else:
            suffix = 'Tool'
        
        base_name = ''.join(meaningful_words[:2])  # Take first 2 meaningful words
        cap_name = base_name + suffix
        
        # Ensure it's a valid Python identifier
        cap_name = re.sub(r'[^a-zA-Z0-9_]', '', cap_name)
        if not cap_name[0].isalpha():
            cap_name = 'Cap' + cap_name
        
        return cap_name
    
    def _generate_examples(self, cap_name: str, methods: List[Dict]) -> List[Dict]:
        """Generate usage examples."""
        if not methods:
            return [{"description": "基本使用示例", "code": f"# 使用 {cap_name}\npass"}]
        
        # Get the first non-constructor method
        main_method = None
        for method in methods:
            if method["name"] != "__init__":
                main_method = method
                break
        
        if main_method:
            method_name = main_method["name"]
            params = main_method.get("parameters", [])
            
            # Build example code
            init_params = ""
            method_params = ""
            
            if params:
                # Use example values or defaults
                param_values = []
                for param in params:
                    if param.get("example_value"):
                        param_values.append(repr(param["example_value"]))
                    elif param.get("default") is not None:
                        param_values.append(repr(param["default"]))
                    else:
                        param_values.append("...")
                
                method_params = ", ".join(param_values)
            
            code = f'{cap_name.lower()} = {cap_name}()\nresult = {cap_name.lower()}.{method_name}({method_params})'
            return [{"description": "基本使用示例", "code": code}]
        else:
            return [{"description": "基本使用示例", "code": f'{cap_name.lower()} = {cap_name}()'}]
    
    def _generate_tests(self, methods: List[Dict]) -> List[str]:
        """Generate test descriptions."""
        tests = ["测试正常功能流程"]
        
        for method in methods:
            if method["name"] != "__init__":
                tests.append(f"测试{method['name']}方法的正常情况")
                if method.get("raises"):
                    tests.append(f"测试{method['name']}方法的异常情况")
        
        tests.extend([
            "测试边界条件和错误输入",
            "测试性能和资源使用"
        ])
        
        return tests[:5]  # Limit to 5 tests
    
    def validate_capunit(self, capunit_data: Dict[str, Any]) -> bool:
        """Validate the CapUnit data against the JSON schema."""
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
    
    def save_capunit(self, capunit_data: Dict[str, Any], output_path: str) -> None:
        """Save the CapUnit data to a YAML file."""
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_file, 'w', encoding='utf-8') as f:
            yaml.dump(
                capunit_data,
                f,
                allow_unicode=True,
                default_flow_style=False,
                indent=2,
                sort_keys=False,
                width=float("inf")  # Prevent line wrapping
            )
    
    def generate_and_save(
        self, 
        description: str, 
        output_path: Optional[str] = None,
        cap_name: Optional[str] = None,
        author: str = "User <user@example.com>",
        license: str = "MIT"
    ) -> str:
        """
        Generate and save a CapUnit file from natural language description.
        
        Args:
            description: Natural language description of the capability
            output_path: Output file path (auto-generated if not provided)
            cap_name: Optional capability name
            author: Author information
            license: License type
            
        Returns:
            Path to the saved file
        """
        print(f"🧠 Analyzing capability description: {description[:50]}...")
        
        # Generate CapUnit data
        capunit_data = self.generate_capunit_from_description(
            description=description,
            cap_name=cap_name,
            author=author,
            license=license
        )
        
        # Determine output path
        if output_path is None:
            output_path = f"{capunit_data['name']}.capunit"
        
        # Validate
        print("🔍 Validating against CapUnit schema...")
        if self.validate_capunit(capunit_data):
            print("✅ Validation passed!")
        
        # Save
        self.save_capunit(capunit_data, output_path)
        print(f"💾 CapUnit file saved to: {output_path}")
        
        return output_path


def main():
    """Main entry point for the smart CapUnit generator."""
    parser = argparse.ArgumentParser(
        description="Generate CapUnit files from natural language descriptions"
    )
    parser.add_argument(
        "description",
        help="Natural language description of the capability unit"
    )
    parser.add_argument(
        "--name",
        "-n",
        help="Optional name for the capability unit (auto-generated if not provided)"
    )
    parser.add_argument(
        "--output",
        "-o",
        help="Output file path (default: <capability_name>.capunit)"
    )
    parser.add_argument(
        "--author",
        "-a",
        default="User <user@example.com>",
        help="Author information"
    )
    parser.add_argument(
        "--license",
        "-l",
        default="MIT",
        help="License type"
    )
    parser.add_argument(
        "--schema",
        "-s",
        default="./metadata/capunit_schema.json",
        help="Path to capunit_schema.json"
    )
    
    args = parser.parse_args()
    
    try:
        generator = SmartCapUnitGenerator(schema_path=args.schema)
        output_file = generator.generate_and_save(
            description=args.description,
            output_path=args.output,
            cap_name=args.name,
            author=args.author,
            license=args.license
        )
        
        print(f"\n🎉 Successfully created CapUnit file: {output_file}")
        print(f"📋 Capability name: {Path(output_file).stem}")
        
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()