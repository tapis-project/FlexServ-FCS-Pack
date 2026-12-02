set -eu
jobs=$(printf '%s' "$FCS_INPUT_JSON" | jq -c '[
    {id:"sum",tool:"add",input:{a:.a,b:.b}},
    {id:"difference",tool:"subtract",input:{a:.c,b:.d}}
]')
joined=$(fcs_parallel --limit 2 --on-error fail_fast "$jobs")
printf '%s\n' "$joined" | jq -c '{sum:.results[0].value.value,difference:.results[1].value.value}'
