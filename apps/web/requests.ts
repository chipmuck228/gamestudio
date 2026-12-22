import { useRef, useState } from "react";

export type Mutation = {
  path: string;
  method: "POST" | "PATCH" | "DELETE";
  body?: string;
  etag?: number;
  label: string;
  name: string;
  key: string;
};

const slot = "studio.pending.v1";
export function pending(): Mutation | null {
  return JSON.parse(sessionStorage.getItem(slot) || "null");
}
export function forget() {
  sessionStorage.removeItem(slot);
}

export function prepare(
  label: string,
  name: string,
  id?: string,
  version?: number,
): Mutation {
  const old = pending();
  if (old && old.label === label && old.name === name) return old;
  const method =
    label === "新建项目" ? "POST" : label === "重命名" ? "PATCH" : "DELETE";
  const op: Mutation = {
    label,
    name,
    method,
    key: crypto.randomUUID(),
    path: old?.path ?? (method === "POST" ? "/projects" : "/projects/" + id),
    body:
      method === "DELETE"
        ? undefined
        : JSON.stringify(
            method === "POST"
              ? { name, target: "godot4" }
              : {
                  name,
                  expected_row_version: old
                    ? JSON.parse(old.body!).expected_row_version
                    : version,
                },
          ),
    etag: method === "DELETE" ? version : undefined,
  };
  sessionStorage.setItem(slot, JSON.stringify(op));
  return op;
}

// A navigation invalidates reads only. A submitted mutation owns its lifecycle.
export function useRequests() {
  const generation = useRef(0),
    writing = useRef(false);
  const [count, setCount] = useState(0);
  const [error, setError] = useState("");
  function invalidate() {
    generation.current++;
    setError("");
  }
  async function run(fn: () => Promise<void>, write = false) {
    if (writing.current) return;
    invalidate();
    const ticket = generation.current;
    writing.current = write;
    setCount((n) => n + 1);
    try {
      await fn();
    } catch (e) {
      if (write || ticket === generation.current)
        setError(
          e instanceof TypeError || e instanceof DOMException
            ? write && pending()
              ? "网络中断或超时，结果未知。请用原请求重试。"
              : "连接失败，请检查服务并重试。"
            : (e as Error).message,
        );
    } finally {
      if (write) writing.current = false;
      setCount((n) => n - 1);
    }
  }
  return { generation, run, invalidate, error, setError, busy: count > 0 };
}
