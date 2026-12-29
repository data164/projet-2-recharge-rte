{# The same 64-bit number has two names #}
{% macro double() -%}
    {{ 'double' if target.type == 'athena' else 'double precision' }}
{%- endmacro %}
