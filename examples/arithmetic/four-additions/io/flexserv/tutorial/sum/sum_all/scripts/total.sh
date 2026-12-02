echo "$FCS_INPUT_JSON" | jq '{total: ([.[]] | add), parts: .}'
