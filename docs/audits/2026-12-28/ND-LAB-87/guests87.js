const waits = DELAYS;
const defect = FAULT;
const observed = window.lab87 = {clicks: [], marks: []};
const list = document.querySelector("#guests");

function appendGuest(button, state, name, delay) {
  document.getElementById(button).onclick = event => {
    if (!event.isTrusted) return;
    observed.clicks.push([state, performance.now()]);
    const update = () => {
      if (state === "both" && defect === "absent") return;
      const row = document.createElement("li");
      row.id = state;
      row.textContent = name;
      list.replaceChildren(row);
      if (state === "both" && defect === "duplicate") {
        list.append(row.cloneNode(true));
      }
      if (state === "both" && defect === "hidden") row.hidden = true;
      observed.marks.push([state, performance.now(), row.getBoundingClientRect().height,
                           performance.now(), row.textContent]);
      if (state === "both" && defect === "brief") {
        setTimeout(() => {
          row.remove();
          observed.removed = performance.now();
        }, 155);
      }
    };
    if (delay === 0) update();
    else setTimeout(update, delay);
  };
}
appendGuest("invite", "first", "Ada", waits[0]);
appendGuest("join", "both", "Ada and Bo", waits[1]);

if (defect === "overlay") {
  const block = document.createElement("div");
  block.style.cssText = "position:absolute;background:black;z-index:10;";
  const box = document.getElementById("join").getBoundingClientRect();
  Object.assign(block.style, {
    left: box.left + "px", top: box.top + "px",
    width: box.width + "px", height: box.height + "px"
  });
  document.body.append(block);
}
