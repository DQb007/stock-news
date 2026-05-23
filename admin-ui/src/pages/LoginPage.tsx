import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { LockKeyhole, Mail } from "lucide-react";
import { login } from "../api/auth";
import { ApiError } from "../api/client";
import { ThemeToggle } from "../components/ThemeToggle";

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: login,
    onSuccess: (user) => {
      queryClient.setQueryData(["auth", "me"], user);
      navigate(location.state?.from?.pathname ?? "/", { replace: true });
    }
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    mutation.mutate({ email, password });
  }

  const errorText =
    mutation.error instanceof ApiError
      ? mutation.error.detail
      : mutation.error instanceof DOMException && mutation.error.name === "AbortError"
        ? "登录超时，请检查本地数据库和 Redis 连接。"
        : "登录失败，请重试。";

  return (
    <main className="login-page">
      <div className="login-theme-action">
        <ThemeToggle />
      </div>
      <section className="login-panel" aria-label="后台登录">
        <div className="login-kicker">Stock News Control</div>
        <h1>登录运维控制台</h1>
        <p>使用后台账号进入事件链路、失败恢复和配置管理。</p>
        <form className="login-form" onSubmit={handleSubmit}>
          <label>
            <span>邮箱</span>
            <div className="input-with-icon">
              <Mail size={18} />
              <input
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                type="email"
                autoComplete="username"
                required
              />
            </div>
          </label>
          <label>
            <span>密码</span>
            <div className="input-with-icon">
              <LockKeyhole size={18} />
              <input
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                type="password"
                autoComplete="current-password"
                required
              />
            </div>
          </label>
          {mutation.isError ? <div className="form-error">{errorText}</div> : null}
          <button className="primary-button" type="submit" disabled={mutation.isPending}>
            {mutation.isPending ? "正在登录" : "登录"}
          </button>
        </form>
      </section>
    </main>
  );
}
