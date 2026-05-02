"""Constants for TypeScript code generation."""

# TypeScript reserved words that need escaping
ts_reserved_words = [
    "break",
    "case",
    "catch",
    "class",
    "const",
    "continue",
    "debugger",
    "default",
    "delete",
    "do",
    "else",
    "enum",
    "export",
    "extends",
    "false",
    "finally",
    "for",
    "function",
    "if",
    "import",
    "in",
    "instanceof",
    "new",
    "null",
    "return",
    "super",
    "switch",
    "this",
    "throw",
    "true",
    "try",
    "typeof",
    "undefined",
    "var",
    "void",
    "while",
    "with",
    "yield",
]

# Cognite property type -> TypeScript type
ts_mapping_types: dict[str, str] = {
    "text": "string",
    "boolean": "boolean",
    "timestamp": "Date",
    "date": "Date",
    "json": "unknown",
    "float32": "number",
    "float64": "number",
    "int32": "number",
    "int64": "number",
    "timeseries": "string",
    "file": "string",
    "sequence": "string",
    "direct": "NodeId",
    "enum": "string",
}

# Cognite TS type -> Filter type name
ts_filter_types: dict[str, str] = {
    "string": "StringFilters",
    "number": "NumberFilters",
    "boolean": "BooleanFilters",
    "Date": "DateFilters",
    "NodeId": "NodeIdFilters",
}

# Types that support range operators (gt, gte, lt, lte)
sortable_types = {"string", "number", "boolean", "Date"}

# Types that are NOT sortable
unsortable_types = {"unknown"}
