"""Serve deterministic OpenAI and Anthropic model replies on loopback."""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path not in {"/v1/chat/completions", "/v1/responses", "/v1/messages"}:
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v1/responses":
            self.send_fixture_response(body)
            return
        if self.path == "/v1/messages":
            self.send_fixture_message(body)
            return
        text = next(item["content"] for item in reversed(body["messages"]) if item["role"] == "user")
        response = {"id": "fixture", "model": body["model"], "created": 0}
        self.send_response(200)
        if body.get("stream"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for delta, reason in [({"role": "assistant", "content": text}, None), ({}, "stop")]:
                chunk = {**response, "object": "chat.completion.chunk", "choices": [
                    {"index": 0, "delta": delta, "finish_reason": reason},
                ]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            response.update(object="chat.completion", choices=[{
                "index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop",
            }])
            self.wfile.write(json.dumps(response).encode())


    def send_fixture_response(self, body):
        prompt = body["input"]
        if not isinstance(prompt, str):
            prompt = next(item["content"] for item in reversed(prompt) if item.get("role") == "user")
        if not isinstance(prompt, str):
            prompt = "".join(part["text"] for part in prompt if part.get("type") == "input_text")
        content = {"type": "output_text", "text": prompt, "annotations": []}
        output = {"id": "msg_fixture", "type": "message", "status": "completed",
                  "role": "assistant", "content": [content]}
        response = {"id": "resp_fixture", "object": "response", "created_at": 0,
                    "model": body["model"], "status": "completed", "output": [output]}
        self.send_response(200)
        if body.get("stream"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            events = [
                {"type": "response.created", "response": {**response, "status": "in_progress", "output": []}},
                {"type": "response.output_text.delta", "delta": prompt,
                 "item_id": output["id"], "output_index": 0, "content_index": 0},
                {"type": "response.completed", "response": response},
            ]
            for i, event in enumerate(events):
                event["sequence_number"] = i
                self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())


    def send_fixture_message(self, body):
        text = next(item["content"] for item in reversed(body["messages"]) if item["role"] == "user")
        if isinstance(text, list):
            text = "".join(block["text"] for block in text if block.get("type") == "text")
        content = {"type": "text", "text": text}
        usage = {"input_tokens": 1, "output_tokens": 1}
        message = {"id": "msg_fixture", "type": "message", "role": "assistant", "model": body["model"],
                   "content": [content], "stop_reason": "end_turn", "stop_sequence": None, "usage": usage}
        self.send_response(200)
        if body.get("stream"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            events = [
                {"type": "message_start", "message": {**message, "content": [], "stop_reason": None}},
                {"type": "content_block_start", "index": 0, "content_block": {**content, "text": ""}},
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
                {"type": "content_block_stop", "index": 0},
                {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                 "usage": {"output_tokens": 1}},
                {"type": "message_stop"},
            ]
            for event in events:
                self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(message).encode())


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Model).serve_forever()
