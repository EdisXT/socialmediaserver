// A static import failure prevents the importing module itself from running.
// Keep recovery independent of the application dependency graph.
import("./app.js?v=05-recovery").then(app => app.start()).catch(() => {
    const error = document.createElement("p");
    error.role = "alert";
    error.textContent = "Vortex could not load. Reload the page. If this persists, try a hard refresh. ";
    const reload = document.createElement("button");
    reload.type = "button";
    reload.textContent = "Reload";
    reload.addEventListener("click", () => location.reload());
    error.append(reload);
    document.body.replaceChildren(error);
});
