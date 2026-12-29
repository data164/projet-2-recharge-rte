{# Use "staging" and "marts" as they are, instead of "public_staging" and "public_marts" #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name or target.schema }}
{%- endmacro %}
