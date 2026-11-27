const themeToggle = document.querySelector(".theme-toggle");

if (themeToggle) {
  const setTheme = (theme) => {
    const isDark = theme === "dark";
    document.documentElement.dataset.theme = isDark ? "dark" : "light";
    themeToggle.setAttribute("aria-pressed", String(isDark));
    const label = isDark ? "Attiva tema chiaro" : "Attiva tema scuro";
    themeToggle.setAttribute("aria-label", label);
    themeToggle.setAttribute("title", label);
  };

  setTheme(document.documentElement.dataset.theme);

  themeToggle.addEventListener("click", () => {
    const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem("sharobooks-theme", theme);
    setTheme(theme);
  });
}
