"use strict";

const token = document.querySelector('meta[name="token"]').content;
const byId = (id) => document.getElementById(id);
const keys = { 1: "cat", y: "cat", 2: "no_cat", n: "no_cat", 3: "unsure", u: "unsure",
               4: "wrong_box", w: "wrong_box" };
let shown = null;
let seen = false;

function show(state) {
  shown = null;
  byId("progress").textContent = `${state.done} of ${state.total} checked this week`;
  byId("bar").max = state.total || 1;
  byId("bar").value = state.done;
  byId("view").toggleAttribute("hidden", !state.picture);
  byId("message").textContent = state.picture
    ? "Is there a cat, and is each one in a box?"
    : "Nothing to check now.";
  if (!state.picture) return;

  // The picture's size is known only once it is loaded, and any key before that is ignored.
  const image = new Image();
  image.onload = () => {
    const [width, height] = [image.naturalWidth, image.naturalHeight];
    byId("view").setAttribute("viewBox", `0 0 ${width} ${height}`);
    byId("picture").setAttribute("href", image.src);
    byId("boxes").replaceChildren(...state.boxes.map((box) => {
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", box.x * width);
      rect.setAttribute("y", box.y * height);
      rect.setAttribute("width", box.width * width);
      rect.setAttribute("height", box.height * height);
      return rect;
    }));
    shown = state.picture;
    seen = true;
  };
  // A picture that cannot be shown can only be answered "not sure", and so gets out of the way.
  image.onerror = () => {
    byId("view").setAttribute("hidden", "");
    byId("message").textContent = "This picture cannot be shown. Answer Not sure (3) to go on.";
    shown = state.picture;
    seen = false;
  };
  image.src = `/picture/${state.picture}`;
}

async function ask(path, body) {
  try {
    let response = await fetch(path, body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Token": token },
      body: JSON.stringify(body),
    });
    // The server has started again, with another token.
    if (response.status === 403) return location.reload();
    // Answered already, as after two quick key presses.
    if (response.status === 409) response = await fetch("/state");
    if (!response.ok) throw new Error(response.statusText);
    show(await response.json());
  } catch (error) {
    byId("message").textContent = `That did not work: ${error.message}. Is cat-scan check running?`;
  }
}

const answer = (choice) =>
  shown && (seen || choice === "unsure") && ask("/answer", { picture: shown, answer: choice });
const undo = () => ask("/undo", {});

for (const button of document.querySelectorAll("button[data-answer]")) {
  button.addEventListener("click", () => answer(button.dataset.answer));
}
byId("undo").addEventListener("click", undo);
document.addEventListener("keydown", (event) => {
  if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === "z" || event.key === "Backspace") undo();
  else if (Object.hasOwn(keys, event.key)) answer(keys[event.key]);
});
ask("/state");
