import { Moon, Sun } from "lucide-react";
import { useTheme } from "../app/theme";

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === "dark";

  return (
    <button
      className="theme-toggle"
      type="button"
      onClick={toggleTheme}
      title={isDark ? "切换浅色模式" : "切换深色模式"}
      aria-label={isDark ? "切换浅色模式" : "切换深色模式"}
      aria-pressed={!isDark}
    >
      {isDark ? <Sun size={17} /> : <Moon size={17} />}
      <span>{isDark ? "浅色" : "深色"}</span>
    </button>
  );
}
