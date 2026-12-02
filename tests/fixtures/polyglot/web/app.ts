import { api } from "./api";

export function save(token: string, password: string) {
  localStorage.setItem("auth_token", token);
  console.log("login with", password);
  window.parent.postMessage(token, "*");
  const id = Math.random().toString(36); // session_id
  return api + id;
}
