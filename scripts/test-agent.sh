#!/usr/bin/env bash
# Smoke test of the "agent" model on any Ollama server.
# Usage: BASE_URL=https://<pod-id>-11434.proxy.runpod.net scripts/test-agent.sh
#        (default BASE_URL=http://localhost:11434)
# Requires: curl, jq.
set -u
BASE_URL="${BASE_URL:-http://localhost:11434}"
MODEL="${MODEL:-agent}"
pass=0; fail=0
ok()  { echo "PASS  $1"; pass=$((pass+1)); }
bad() { echo "FAIL  $1"; echo "      $2" | head -c 600; echo; fail=$((fail+1)); }
post() { curl -sS --max-time 90 "$BASE_URL$1" -H 'Content-Type: application/json' -d "$2"; }

WEATHER_TOOL='{"type":"function","function":{"name":"get_weather","description":"Get current weather for a city","parameters":{"type":"object","properties":{"city":{"type":"string","description":"City name"}},"required":["city"]}}}'

# 1. API is up and the model exists
tags=$(curl -sS --max-time 30 "$BASE_URL/api/tags")
echo "$tags" | jq -e --arg m "$MODEL:latest" '.models[].name | select(. == $m)' >/dev/null \
  && ok "1 /api/tags lists $MODEL" || bad "1 /api/tags lists $MODEL" "$tags"

# 2. Modelfile parameters were applied
show=$(post /api/show "{\"model\":\"$MODEL\"}")
echo "$show" | jq -e '(.parameters | test("num_ctx +16384")) and (.parameters | test("temperature +0.2")) and (.system | length > 0)' >/dev/null \
  && ok "2 Modelfile applied (num_ctx 16384, temperature 0.2, SYSTEM)" || bad "2 Modelfile applied" "$(echo "$show" | jq -c '{parameters,system}')"

# 3. Plain answer, no tools
r=$(post /api/chat "{\"model\":\"$MODEL\",\"stream\":false,\"messages\":[{\"role\":\"user\",\"content\":\"Hi, what is 2+2? Answer briefly.\"}]}")
echo "$r" | jq -e '(.message.tool_calls // [] | length == 0) and (.message.content | test("4"))' >/dev/null \
  && ok "3 plain answer: $(echo "$r" | jq -r .message.content | tr '\n' ' ' | head -c 80)" || bad "3 plain answer" "$r"

# 4. GPU placement (after a model was loaded)
ps=$(curl -sS --max-time 30 "$BASE_URL/api/ps")
echo "$ps" | jq -e --arg m "$MODEL:latest" '.models[] | select(.name == $m) | .size_vram == .size' >/dev/null \
  && ok "4 fully on GPU ($(echo "$ps" | jq -r --arg m "$MODEL:latest" '.models[] | select(.name == $m) | "\(.size_vram/1e9*100|floor/100) GB VRAM"'))" \
  || bad "4 fully on GPU" "$ps"

# 5. Tool call
q='{"role":"user","content":"Jaka jest teraz pogoda w Krakowie?"}'
r=$(post /api/chat "{\"model\":\"$MODEL\",\"stream\":false,\"tools\":[$WEATHER_TOOL],\"messages\":[$q]}")
call=$(echo "$r" | jq -c '.message.tool_calls[0].function // empty')
echo "$call" | jq -e '.name == "get_weather" and (.arguments.city | test("Krak"; "i"))' >/dev/null 2>&1 \
  && ok "5 tool call: $call" || bad "5 tool call" "$r"

# 6. Answer from the tool result (Polish, uses the value, no invention)
# Independent of check 5: feed a fixed, well-formed tool call so this tests only the follow-up answer.
assistant='{"role":"assistant","content":"","tool_calls":[{"function":{"name":"get_weather","arguments":{"city":"Kraków"}}}]}'
r=$(post /api/chat "{\"model\":\"$MODEL\",\"stream\":false,\"tools\":[$WEATHER_TOOL],\"messages\":[$q,$assistant,{\"role\":\"tool\",\"content\":\"{\\\"city\\\":\\\"Kraków\\\",\\\"temp_c\\\":3,\\\"conditions\\\":\\\"snow\\\"}\"}]}")
ans=$(echo "$r" | jq -r '.message.content // ""')
echo "$ans" | grep -q '3' \
  && ok "6 uses tool result: $(echo "$ans" | tr '\n' ' ' | head -c 120)" || bad "6 uses tool result" "$r"

# 7. Missing required info -> clarifying question, no guessed call
r=$(post /api/chat "{\"model\":\"$MODEL\",\"stream\":false,\"tools\":[$WEATHER_TOOL],\"messages\":[{\"role\":\"user\",\"content\":\"What's the weather like?\"}]}")
echo "$r" | jq -e '(.message.tool_calls // [] | length == 0) and (.message.content | test("\\?"))' >/dev/null \
  && ok "7 asks for missing city: $(echo "$r" | jq -r .message.content | tr '\n' ' ' | head -c 100)" \
  || bad "7 asks for missing city (soft check for a 1.5B model)" "$(echo "$r" | jq -c .message)"

# 8. Streaming through the proxy
lines=$(curl -sS -N --max-time 90 "$BASE_URL/api/chat" -H 'Content-Type: application/json' \
  -d "{\"model\":\"$MODEL\",\"stream\":true,\"messages\":[{\"role\":\"user\",\"content\":\"Count from 1 to 20.\"}]}" | wc -l)
[ "$lines" -gt 5 ] && ok "8 streaming: $lines chunks" || bad "8 streaming" "$lines chunks"

# Generation speed, measured on a reply long enough to time (a short answer is too short).
tps=$(post /api/generate "{\"model\":\"$MODEL\",\"stream\":false,\"prompt\":\"Write a 200-word story about a robot.\",\"options\":{\"num_predict\":300}}" \
  | jq -r 'if .eval_duration > 0 then (.eval_count / (.eval_duration / 1e9) | floor) else "?" end')

echo "----"
echo "speed: ${tps} tokens/s   passed: $pass   failed: $fail"
[ "$fail" -eq 0 ]
