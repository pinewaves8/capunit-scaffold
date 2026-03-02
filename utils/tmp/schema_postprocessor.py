# utils/schema_postprocessor.py
import yaml
import json
from typing import Any, Dict, List, Union, Optional
from pathlib import Path

class SchemaAwarePostProcessor:
    def __init__(self, schema_path: Union[str, Path]):
        self.schema_path = Path(schema_path)
        if not self.schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")
        with open(self.schema_path, "r", encoding="utf-8") as f:
            self.schema = yaml.safe_load(f)

    def post_process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._fix_object(data, self.schema, path="root")

    def _fix_object(self, obj: Any, schema: Dict[str, Any], path: str) -> Dict[str, Any]:
        if not isinstance(obj, dict):
            obj = {}
        fixed = {}
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))
        for field_name, field_schema in properties.items():
            value = obj.get(field_name)
            full_path = f"{path}.{field_name}"
            fixed_value = self._fix_field(value, field_schema, full_path)
            if fixed_value is not None or field_name in required:
                fixed[field_name] = fixed_value
        return fixed

    def _fix_field(self, value: Any, field_schema: Dict[str, Any], field_name: str) -> Any:
        field_type = field_schema.get("type")
        if isinstance(field_type, list):
            for t in field_type:
                try:
                    temp_schema = {**field_schema, "type": t}
                    candidate = self._fix_by_type(value, t, temp_schema, field_name)
                    if self._is_valid_for_type(candidate, t):
                        return candidate
                except Exception:
                    continue
            non_null = [t for t in field_type if t != "null"]
            if non_null:
                return self._fix_by_type(value, non_null[0], {**field_schema, "type": non_null[0]}, field_name)
            return None
        if field_type is None:
            return value
        return self._fix_by_type(value, field_type, field_schema, field_name)

    def _fix_by_type(self, value: Any, target_type: str, field_schema: Dict[str, Any], field_name: str) -> Any:
        if target_type == "string":
            if value is None:
                return "" if "default" not in field_schema else field_schema["default"]
            return str(value)
        elif target_type == "integer":
            try:
                return int(float(value)) if value is not None else 0
            except (ValueError, TypeError):
                return 0
        elif target_type == "number":
            try:
                return float(value) if value is not None else 0.0
            except (ValueError, TypeError):
                return 0.0
        elif target_type == "boolean":
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes", "on")
            return bool(value)
        elif target_type == "array":
            items_schema = field_schema.get("items", {})
            if value is None:
                return []
            if isinstance(value, list):
                item_type = items_schema.get("type")
                if item_type == "object":
                    return [
                        self._fix_object(item, items_schema, f"{field_name}[{i}]")
                        if isinstance(item, dict) else item
                        for i, item in enumerate(value)
                    ]
                elif item_type in ("string", "integer", "number", "boolean"):
                    return [
                        self._fix_by_type(item, item_type, items_schema, f"{field_name}[{i}]")
                        for i, item in enumerate(value)
                    ]
                else:
                    return value
            elif isinstance(value, dict):
                flat_list = []
                for k, v in value.items():
                    if isinstance(v, list):
                        flat_list.extend([f"[{k}] {item}" if isinstance(item, str) else str(item) for item in v])
                    else:
                        flat_list.append(f"[{k}] {v}")
                return flat_list
            else:
                return [str(value)]
        elif target_type == "object":
            if value is None:
                value = {}
            if isinstance(value, dict):
                return self._fix_object(value, field_schema, field_name)
            else:
                if isinstance(value, str):
                    try:
                        parsed = json.loads(value)
                        if isinstance(parsed, dict):
                            return self._fix_object(parsed, field_schema, field_name)
                    except json.JSONDecodeError:
                        pass
                return self._fix_object({}, field_schema, field_name)
        else:
            return value if value is not None else {}

    def _is_valid_for_type(self, value: Any, typ: str) -> bool:
        if typ == "string":
            return isinstance(value, str)
        elif typ == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        elif typ == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        elif typ == "boolean":
            return isinstance(value, bool)
        elif typ == "array":
            return isinstance(value, list)
        elif typ == "object":
            return isinstance(value, dict)
        elif typ == "null":
            return value is None
        return True