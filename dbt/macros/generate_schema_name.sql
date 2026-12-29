{# PostgreSQL: "staging" and "marts" as they are. Athena: everything in the database of this project #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ target.schema if target.type == 'athena' or not custom_schema_name else custom_schema_name }}
{%- endmacro %}
