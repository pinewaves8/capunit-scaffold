# utils/smart_capunit_generator.py
import os
import sys
import json
import yaml
import re
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any

# Try to import optional dependencies
JSONSCHEMA_AVAILABLE = False
try:
    import jsonschema
    JSONSCHEMA_AVAILABLE = True
except ImportError:
    pass

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

from utils.schema_postprocessor import SchemaAwarePostProcessor


class SmartCapUnitGenerator:
    def __init__(self, schema_path: str = "./metadata/capunit_spec.yaml", use_llm: bool = False):
        self.use_llm = use_llm
        self.schema_path = Path(schema_path)
        if not self.schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")

        # Load schema for validation
        with open(self.schema_path, 'r', encoding='utf-8') as f:
            self.schema = yaml.safe_load(f)

        # Initialize post-processor
        self.post_processor = SchemaAwarePostProcessor(self.schema_path)

        # Setup LLM client if needed
        if self.use_llm:
            if not OPENAI_AVAILABLE:
                raise ImportError("OpenAI library not installed. Run: pip install openai")
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY environment variable not set")
            self.client = OpenAI(api_key=api_key)
            self.model = "gpt-4o-mini"  # or your preferred model

    def generate(self, description: str, name: Optional[str] = None) -> Dict[str, Any]:
        if self.use_llm:
            data = self._generate_with_llm(description, name)
        else:
            data = self._generate_with_rules(description, name)
        
        # Final fallback for class_name
        if not data.get("interface", {}).get("class_name"):
            data.setdefault("interface", {})["class_name"] = name or self._infer_class_name(description)

        # Validate
        self.validate_capunit(data)
        return data

    def _infer_class_name(self, description: str) -> str:
        if any(c.isascii() for c in description):
            words = re.findall(r'[A-Za-z]+', description)
            if words:
                name = ''.join(word.capitalize() for word in words)
                if not name.endswith(('Client', 'Tool', 'Processor', 'Service', 'Handler')):
                    name += 'Client'
                return name
        return "CapUnitClient"

    def _generate_with_llm(self, description: str, cap_name: Optional[str] = None) -> Dict[str, Any]:
        system_prompt = (
            "You are an expert Python architect. Generate a complete CapUnit spec in valid JSON.\n"
            "Rules:\n"
            "- Output ONLY JSON, no extra text.\n"
            "- The 'tests' field MUST be a list of strings.\n"
            "- The 'examples' field MUST be a list of objects with 'description' and 'code'.\n"
            "- 'interface.class_name' must be a PascalCase string like 'WeatherClient'.\n"
            "- Methods must have: name, description, parameters (list of {name,type,description,required,default}), returns, raises.\n"
            "- Use realistic types: str, int, pathlib.Path, etc.\n"
            "- Set status='planning', python_version='>=3.8,<3.14'.\n"
        )
        user_prompt = f"Description: {description}"
        if cap_name:
            user_prompt += f"\nSuggested name: {cap_name}"

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
                max_tokens=2000
            )
            content = response.choices[0].message.content
            data = json.loads(content)

            today = datetime.now().strftime("%Y-%m-%d")
            defaults = {
                "version": "1.0.0",
                "created": today,
                "updated": today,
                "author": "User <user@example.com>",
                "license": "MIT",
                "python_version": ">=3.8,<3.14",
                "status": "planning"
            }
            for k, v in defaults.items():
                data.setdefault(k, v)

            # Inject class_name early
            expected_class = cap_name or self._infer_class_name(description)
            if "interface" not in data:
                data["interface"] = {}
            if not data["interface"].get("class_name"):
                data["interface"]["class_name"] = expected_class

            # Post-process
            data = self.post_processor.post_process(data)

            return data

        except Exception as e:
            print(f"⚠️ LLM failed ({e}), falling back to rule engine.", file=sys.stderr)
            return self._generate_with_rules(description, cap_name)

    def _generate_with_rules(self, description: str, cap_name: Optional[str] = None) -> Dict[str, Any]:
        class_name = cap_name or self._infer_class_name(description)
        return {
            "name": class_name,
            "version": "1.0.0",
            "description": description,
            "interface": {
                "class_name": class_name,
                "methods": [
                    {
                        "name": "__init__",
                        "description": "Initialize the client",
                        "parameters": [{"name": "api_key", "type": "str", "description": "API key", "required": True, "default": None}],
                        "returns": "None",
                        "raises": []
                    }
                ]
            },
            "tests": ["Test initialization", "Test basic usage"],
            "examples": [{
                "description": "Basic usage",
                "code": f"client = {class_name}(api_key='YOUR_KEY')\nweather = client.get_weather('Beijing')"
            }],
            "dependencies": {"external": ["requests>=2.25.0"], "built_in": ["json", "os"]},
            "created": datetime.now().strftime("%Y-%m-%d"),
            "updated": datetime.now().strftime("%Y-%m-%d"),
            "author": "User <user@example.com>",
            "license": "MIT",
            "python_version": ">=3.8,<3.14",
            "status": "planning"
        }

    def validate_capunit(self, data: Dict[str, Any]) -> bool:
        if not JSONSCHEMA_AVAILABLE:
            return True
        try:
            jsonschema.validate(instance=data, schema=self.schema)
            return True
        except Exception as e:
            raise ValueError(f"Validation failed: {e}")

    def save_to_file(self, data: Dict[str, Any], output_dir: str = "./capunits"):
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        name = data.get("name", "CapUnit")
        filepath = Path(output_dir) / f"{name}.capunit"
        with open(filepath, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False, indent=2)
        print(f"✅ CapUnit saved to: {filepath}")


# CLI Entry Point
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Generate a CapUnit specification")
    parser.add_argument("description", help="Natural language description of the capability")
    parser.add_argument("--name", help="Suggested CapUnit name (PascalCase)")
    parser.add_argument("--llm", action="store_true", help="Use LLM for generation")
    args = parser.parse_args()

    generator = SmartCapUnitGenerator(use_llm=args.llm)
    try:
        capunit = generator.generate(args.description, args.name)
        generator.save_to_file(capunit)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)