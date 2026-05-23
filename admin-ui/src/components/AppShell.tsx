import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Bot,
  ClipboardList,
  FileClock,
  History,
  LogOut,
  MailWarning,
  Newspaper,
  RadioTower,
  ShieldCheck,
  Sparkles,
  Users,
  WalletCards
} from "lucide-react";
import { FormEvent, useState, type ReactNode } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { logout, updateProfile } from "../api/auth";
import { ApiError } from "../api/client";
import { useAuth } from "../app/auth";
import { DetailDrawer } from "./DetailDrawer";
import { ThemeToggle } from "./ThemeToggle";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  group: string;
}

const navItems: NavItem[] = [
  { to: "/", label: "控制台", icon: <BarChart3 size={18} />, group: "总览" },
  { to: "/failures", label: "最近失败", icon: <AlertTriangle size={18} />, group: "总览" },
  { to: "/candidates", label: "候选事件", icon: <ClipboardList size={18} />, group: "事件链路" },
  { to: "/ai-assessments", label: "AI 评分", icon: <Bot size={18} />, group: "事件链路" },
  { to: "/push-decisions", label: "推送决策", icon: <RadioTower size={18} />, group: "事件链路" },
  { to: "/email-deliveries", label: "邮件记录", icon: <MailWarning size={18} />, group: "事件链路" },
  { to: "/pipeline-traces", label: "流水线追踪", icon: <FileClock size={18} />, group: "失败恢复" },
  { to: "/dead-letters", label: "死信任务", icon: <Activity size={18} />, group: "失败恢复" },
  { to: "/watchlist", label: "自选股", icon: <WalletCards size={18} />, group: "配置管理" },
  { to: "/sources", label: "新闻源", icon: <Newspaper size={18} />, group: "配置管理" },
  { to: "/recipients", label: "收件人", icon: <Users size={18} />, group: "配置管理" },
  { to: "/admin-users", label: "后台用户", icon: <ShieldCheck size={18} />, group: "安全审计" },
  { to: "/audit-logs", label: "审计日志", icon: <History size={18} />, group: "安全审计" }
];

export function AppShell() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [profileOpen, setProfileOpen] = useState(false);
  const logoutMutation = useMutation({
    mutationFn: logout,
    onSettled: () => {
      queryClient.clear();
      navigate("/login", { replace: true });
    }
  });
  const groups = [...new Set(navItems.map((item) => item.group))];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">
            <Sparkles size={24} />
          </div>
          <div>
            <div className="brand-title">Stock News</div>
            <div className="brand-subtitle">v0.2.0</div>
          </div>
        </div>
        <nav className="side-nav" aria-label="后台导航">
          {groups.map((group) => (
            <div className="nav-group" key={group}>
              <div className="nav-group-title">{group}</div>
              {navItems
                .filter((item) => item.group === group)
                .map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
                  >
                    {item.icon}
                    <span>{item.label}</span>
                  </NavLink>
                ))}
            </div>
          ))}
        </nav>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div>
            <h1>股票新闻运维控制台</h1>
            <p>监控候选事件、AI 评分、推送决策和失败恢复。</p>
          </div>
          <div className="topbar-actions">
            <button className="icon-button" type="button" title="通知">
              <Bell size={18} />
            </button>
            <ThemeToggle />
            <div className="user-chip">
              <button
                className="user-chip-main"
                type="button"
                onClick={() => setProfileOpen(true)}
                title="修改个人信息"
              >
                <div className="avatar-mark">{initials(user.email)}</div>
                <div>
                  <strong>{user.email}</strong>
                  <span>{roleLabel(user.role)}</span>
                </div>
              </button>
              <button
                className="icon-button"
                type="button"
                title="退出登录"
                onClick={() => logoutMutation.mutate()}
              >
                <LogOut size={18} />
              </button>
            </div>
          </div>
        </header>
        <main className="page-surface">
          <Outlet />
        </main>
      </div>
      <ProfileDrawer open={profileOpen} onClose={() => setProfileOpen(false)} />
    </div>
  );
}

function ProfileDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState(user.email);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const profileMutation = useMutation({
    mutationFn: updateProfile,
    onSuccess: (nextUser) => {
      queryClient.setQueryData(["auth", "me"], nextUser);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setError(null);
      onClose();
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : "保存失败")
  });

  if (!open) {
    return null;
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!currentPassword) {
      setError("请输入当前密码");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("两次输入的新密码不一致");
      return;
    }
    profileMutation.mutate({
      email,
      current_password: currentPassword,
      new_password: newPassword || undefined
    });
  }

  return (
    <DetailDrawer
      open={open}
      title="个人设置"
      subtitle="修改当前登录账号的邮箱和密码。"
      className="form-drawer"
      onClose={onClose}
      footer={
        <div className="form-footer-actions">
          <button className="ghost-button text-button" type="button" onClick={onClose}>
            取消
          </button>
          <button className="primary-button compact" type="submit" form="profile-form" disabled={profileMutation.isPending}>
            {profileMutation.isPending ? "正在保存" : "保存"}
          </button>
        </div>
      }
    >
      <form className="resource-form" id="profile-form" onSubmit={handleSubmit}>
        <label className="resource-field">
          <span>邮箱</span>
          <input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
        </label>
        <label className="resource-field">
          <span>当前密码</span>
          <input
            type="password"
            required
            value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
          />
        </label>
        <label className="resource-field">
          <span>新密码</span>
          <input
            type="password"
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
            placeholder="不修改密码可留空"
          />
        </label>
        <label className="resource-field">
          <span>确认新密码</span>
          <input
            type="password"
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
            placeholder="再次输入新密码"
          />
        </label>
        {error ? <div className="form-error">{error}</div> : null}
      </form>
    </DetailDrawer>
  );
}

function roleLabel(role: string) {
  return role === "admin" ? "管理员" : role === "operator" ? "运维" : "只读";
}

function initials(email: string) {
  return email.slice(0, 2).toUpperCase();
}
