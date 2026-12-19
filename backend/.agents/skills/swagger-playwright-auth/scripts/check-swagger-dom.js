async () => {
  const target = "";
  const routes = new Set();
  const root = document.scrollingElement;
  const closed = '.opblock-tag button[aria-expanded="false"]';
  const loading = ".loading-container .loading";
  const deadline = Date.now() + 20000;
  let stable = 0;
  let previous;
  const current = () =>
    [...document.querySelectorAll(".opblock-summary")].find((summary) => {
      const method = summary
        .querySelector(".opblock-summary-method")
        ?.textContent.trim();
      const el = summary.querySelector(".opblock-summary-path");
      const path = (el?.dataset.path || el?.textContent || "").replace(
        /\s+/g,
        "",
      );
      return `${method} ${path}` === target;
    });
  if (!target || !current()) root.scrollTop = 0;
  while (Date.now() < deadline && stable < 3) {
    document.querySelectorAll(closed).forEach((button) => button.click());
    await new Promise((resolve) => setTimeout(resolve, 150));
    for (const block of document.querySelectorAll(".opblock-summary")) {
      const method = block
        .querySelector(".opblock-summary-method")
        ?.textContent.trim();
      const el = block.querySelector(".opblock-summary-path");
      const path = (
        el?.getAttribute("data-path") ||
        el?.textContent ||
        ""
      ).replace(/\s+/g, "");
      if (!method || !path) continue;
      const route = `${method} ${path}`;
      routes.add(route);
      if (route === target) {
        block.scrollIntoView({ block: "center", behavior: "instant" });
        let clicked = false;
        for (let attempt = 0; attempt < 20; attempt++) {
          await new Promise((resolve) => setTimeout(resolve, 150));
          const summary = current();
          const control = summary?.querySelector(".opblock-summary-control");
          if (!control) continue;
          if (control.getAttribute("aria-expanded") === "false" && !clicked) {
            control.click();
            clicked = true;
            continue;
          }
          const panel = summary.closest(".opblock");
          const action =
            panel?.querySelector(".execute") ||
            panel?.querySelector(".try-out__btn");
          if (
            control.getAttribute("aria-expanded") === "true" &&
            action?.getClientRects().length
          ) {
            action.scrollIntoView({ block: "center", behavior: "instant" });
            return {
              found: true,
              opened: true,
              route,
              editing: action.matches(".execute"),
            };
          }
        }
        return { found: true, opened: false, route, clicked };
      }
    }
    const bottom = root.scrollTop + root.clientHeight >= root.scrollHeight - 1;
    const state = `${root.scrollHeight}:${routes.size}`;
    const ready =
      routes.size && !document.querySelector(`${closed}, ${loading}`);
    stable = bottom && ready && state === previous ? stable + 1 : 0;
    previous = state;
    if (!bottom) root.scrollTop += Math.floor(root.clientHeight * 0.8);
  }
  if (target) return { found: false, target, complete: stable === 3 };
  return {
    complete: stable === 3,
    groups: document.querySelectorAll(".opblock-tag").length,
    operations: routes.size,
    loading: Boolean(document.querySelector(loading)),
    routes: [...routes].sort(),
  };
};
