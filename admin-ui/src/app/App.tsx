import { QueryClientProvider } from "@tanstack/react-query";
import { AppRouter } from "./router";
import { queryClient } from "./queryClient";
import { ThemeProvider } from "./theme";

export function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AppRouter />
      </QueryClientProvider>
    </ThemeProvider>
  );
}
