# Fixture: a grammar production quoted in a blockquote

Expected: no findings. The LRM writes `{ , parameter_declaration }`; this
copy re-spaces it, which is formatting, not a misquote.

LRM-2023 Annex A.2 attaches the range clause to the assignment itself:

> module_parameter_port_list ::= #( parameter_declaration {, parameter_declaration} )
