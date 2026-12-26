"""Phase 7 safe, allowlisted tool execution framework with strict workspace sandboxing.

Security guarantees:
- NO unrestricted shell or operating-system command execution.
- All filesystem tools are strictly confined to per-user isolated workspace directories
  under D:/new-project/RK-NEURAL-OS/backend/.workspaces/<user_id>.
- Path traversal (../, absolute paths, symlink escapes) is blocked unconditionally.
- Secret/env files (.env, *.key, *.pem, id_rsa) are blocked from read/write.
- safe_compute uses an AST-restricted arithmetic evaluator (never eval()).
- approved_http_get enforces https:// only and blocks loopback/private/link-local IPs.
- Every tool action is hashed (SHA-256) to bind human approvals to exact parameters.
"""

from __future__ import annotations

import ast
import asyncio
from dataclasses import dataclass
import hashlib
import ipaddress
import json
import math
import operator
from pathlib import Path
import socket
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

import httpx

from app.core.exceptions import AppError, BadGatewayError, ForbiddenError

WORKSPACE_BASE = Path(__file__).resolve().parents[2] / ".workspaces"
MAX_FILE_BYTES = 128 * 1024  # 128 KB per read/write
BLOCKED_FILENAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519"}
BLOCKED_SUFFIXES = {".pem", ".key", ".pfx", ".p12", ".secret"}

_SAFE_BINOPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_SAFE_UNARYOPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_SAFE_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "ceil": math.ceil,
    "floor": math.floor,
}


@dataclass(frozen=True)
class ToolDefinition:
    """Allowlisted tool metadata exposed to operators and agents."""

    name: str
    description: str
    risk_level: str  # low | medium | high
    requires_approval: bool
    reversible: bool
    timeout_seconds: float
    example_input: dict[str, Any]


TOOL_REGISTRY: dict[str, ToolDefinition] = {
    "workspace_list_files": ToolDefinition(
        name="workspace_list_files",
        description="List files inside the operator's isolated workspace directory (read-only).",
        risk_level="low",
        requires_approval=False,
        reversible=False,
        timeout_seconds=5.0,
        example_input={"subdir": ""},
    ),
    "workspace_read_file": ToolDefinition(
        name="workspace_read_file",
        description="Read a text file inside the operator's isolated workspace (max 128 KB, blocks secrets).",
        risk_level="low",
        requires_approval=False,
        reversible=False,
        timeout_seconds=5.0,
        example_input={"path": "notes.txt"},
    ),
    "workspace_write_file": ToolDefinition(
        name="workspace_write_file",
        description="Create or overwrite a text file inside the isolated workspace (approval required, reversible).",
        risk_level="medium",
        requires_approval=True,
        reversible=True,
        timeout_seconds=5.0,
        example_input={"path": "report.md", "content": "# Execution Report\n"},
    ),
    "data_transform_json": ToolDefinition(
        name="data_transform_json",
        description="Safely inspect, sort, filter, or summarize structured JSON arrays/objects.",
        risk_level="low",
        requires_approval=False,
        reversible=False,
        timeout_seconds=5.0,
        example_input={"items": [3, 1, 2], "operation": "stats"},
    ),
    "safe_compute": ToolDefinition(
        name="safe_compute",
        description="Evaluate restricted arithmetic/math expressions via AST (no eval, no imports).",
        risk_level="low",
        requires_approval=False,
        reversible=False,
        timeout_seconds=3.0,
        example_input={"expression": "(42 * 3) + sqrt(16)"},
    ),
    "approved_http_get": ToolDefinition(
        name="approved_http_get",
        description="Perform an approved read-only HTTPS GET to a public host (blocks private/local IPs).",
        risk_level="high",
        requires_approval=True,
        reversible=False,
        timeout_seconds=10.0,
        example_input={"url": "https://example.com"},
    ),
}


def compute_action_hash(tool_name: str, input_payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash binding approval to exact tool + parameters."""
    canonical = json.dumps(
        {"tool_name": tool_name, "input_payload": input_payload},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_user_workspace(user_id: UUID) -> Path:
    """Return and ensure the isolated per-user workspace root directory."""
    root = (WORKSPACE_BASE / str(user_id)).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _is_blocked_secret_file(path: Path) -> bool:
    name_lower = path.name.lower()
    return (
        name_lower == ".env"
        or name_lower.startswith(".env.")
        or name_lower in BLOCKED_FILENAMES
        or path.suffix.lower() in BLOCKED_SUFFIXES
    )


def _resolve_safe_path(user_id: UUID, relative_path: str) -> Path:
    """Resolve relative_path strictly inside the user's isolated workspace or raise 403."""
    if not isinstance(relative_path, str):
        raise ForbiddenError("Path must be a string")
    raw = relative_path.strip()
    if raw.startswith(("/", "\\")) or (len(raw) >= 2 and raw[1] == ":"):
        raise ForbiddenError("Absolute paths are not permitted inside workspace tools")

    root = get_user_workspace(user_id)
    target = (root / raw).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ForbiddenError("Path traversal outside isolated workspace is forbidden") from exc

    if _is_blocked_secret_file(target):
        raise ForbiddenError(f"Access to sensitive file '{target.name}' is forbidden")
    return target


def _eval_ast_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise AppError("Exponent exceeds safe limit (1000)")
        return _SAFE_BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
        return _SAFE_UNARYOPS[type(node.op)](_eval_ast_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        args = [_eval_ast_node(a) for a in node.args]
        return _SAFE_FUNCS[node.func.id](*args)
    raise ForbiddenError(f"Disallowed expression construct: {type(node).__name__}")


def _validate_public_https_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise ForbiddenError("Only https:// URLs with a valid hostname are permitted")
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        raise ForbiddenError("Local/internal hostnames are blocked (SSRF protection)")
    try:
        infos = socket.getaddrinfo(host, 443)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise ForbiddenError(f"Target IP '{ip}' is blocked (SSRF protection)")
    except socket.gaierror as exc:
        raise BadGatewayError(f"Unable to resolve host '{host}': {exc}") from exc
    return url.strip()


def list_tools() -> list[ToolDefinition]:
    return list(TOOL_REGISTRY.values())


def get_tool(tool_name: str) -> ToolDefinition:
    tool = TOOL_REGISTRY.get(tool_name)
    if tool is None:
        raise ForbiddenError(f"Tool '{tool_name}' is not in the Phase 7 allowlist")
    return tool


async def execute_tool(
    tool_name: str,
    input_payload: dict[str, Any],
    user_id: UUID,
) -> dict[str, Any]:
    """Execute an allowlisted tool inside strict safety and timeout bounds."""
    tool = get_tool(tool_name)

    async def _run() -> dict[str, Any]:
        if tool_name == "workspace_list_files":
            subdir = str(input_payload.get("subdir") or "")
            target = _resolve_safe_path(user_id, subdir) if subdir else get_user_workspace(user_id)
            if not target.exists():
                return {"files": [], "root": str(get_user_workspace(user_id).name)}
            root = get_user_workspace(user_id)
            files = sorted(
                str(p.relative_to(root)).replace("\\", "/")
                for p in target.rglob("*")
                if p.is_file() and not _is_blocked_secret_file(p)
            )
            return {"files": files[:200], "count": len(files)}

        if tool_name == "workspace_read_file":
            rel = str(input_payload.get("path") or "")
            if not rel:
                raise AppError("Parameter 'path' is required")
            target = _resolve_safe_path(user_id, rel)
            if not target.exists() or not target.is_file():
                raise AppError(f"Workspace file '{rel}' does not exist")
            raw = target.read_bytes()
            if len(raw) > MAX_FILE_BYTES:
                raise AppError(f"File exceeds safe read limit ({MAX_FILE_BYTES} bytes)")
            return {"path": rel, "content": raw.decode("utf-8", errors="replace"), "size_bytes": len(raw)}

        if tool_name == "workspace_write_file":
            rel = str(input_payload.get("path") or "")
            content = str(input_payload.get("content") or "")
            if not rel:
                raise AppError("Parameter 'path' is required")
            encoded = content.encode("utf-8")
            if len(encoded) > MAX_FILE_BYTES:
                raise AppError(f"Content exceeds safe write limit ({MAX_FILE_BYTES} bytes)")
            target = _resolve_safe_path(user_id, rel)
            existed = target.exists()
            previous_content = target.read_text(encoding="utf-8", errors="replace") if existed else None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(encoded)
            return {
                "path": rel,
                "size_bytes": len(encoded),
                "existed_before": existed,
                "previous_content": previous_content,
                "reversible": True,
            }

        if tool_name == "data_transform_json":
            items = input_payload.get("items")
            op = str(input_payload.get("operation") or "stats").lower()
            if not isinstance(items, list):
                raise AppError("Parameter 'items' must be a JSON array")
            if op == "sort":
                return {"operation": "sort", "result": sorted(items)}
            if op == "unique":
                seen: list[Any] = []
                for it in items:
                    if it not in seen:
                        seen.append(it)
                return {"operation": "unique", "result": seen, "count": len(seen)}
            nums = [x for x in items if isinstance(x, (int, float)) and not isinstance(x, bool)]
            return {
                "operation": "stats",
                "count": len(items),
                "numeric_count": len(nums),
                "sum": sum(nums) if nums else 0,
                "min": min(nums) if nums else None,
                "max": max(nums) if nums else None,
            }

        if tool_name == "safe_compute":
            expr = str(input_payload.get("expression") or "").strip()
            if not expr or len(expr) > 200:
                raise AppError("Parameter 'expression' must be 1..200 characters")
            try:
                tree = ast.parse(expr, mode="eval")
            except SyntaxError as exc:
                raise AppError(f"Invalid expression syntax: {exc}") from exc
            result = _eval_ast_node(tree)
            return {"expression": expr, "result": result}

        if tool_name == "approved_http_get":
            url = _validate_public_https_url(str(input_payload.get("url") or ""))
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
                resp = await client.get(url, headers={"User-Agent": "RK-NEURAL-OS/0.7"})
            return {
                "url": url,
                "status_code": resp.status_code,
                "content_type": resp.headers.get("content-type", ""),
                "body_preview": resp.text[:2000],
            }

        raise ForbiddenError(f"Tool '{tool_name}' handler not implemented")

    try:
        return await asyncio.wait_for(_run(), timeout=tool.timeout_seconds)
    except asyncio.TimeoutError as exc:
        raise BadGatewayError(f"Tool '{tool_name}' timed out after {tool.timeout_seconds}s") from exc


def rollback_workspace_write(user_id: UUID, output_payload: dict[str, Any]) -> dict[str, Any]:
    """Restore previous file content or remove newly created file from workspace."""
    rel = str(output_payload.get("path") or "")
    target = _resolve_safe_path(user_id, rel)
    if output_payload.get("existed_before"):
        prev = str(output_payload.get("previous_content") or "")
        target.write_text(prev, encoding="utf-8")
        return {"rolled_back": True, "action": "restored_previous_content", "path": rel}
    if target.exists():
        target.unlink()
    return {"rolled_back": True, "action": "deleted_created_file", "path": rel}
