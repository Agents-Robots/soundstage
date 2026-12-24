/* The page's moving pictures. Without this script every clip is a still with the browser's own controls. */

const calm = matchMedia("(prefers-reduced-motion: reduce)").matches || Boolean(navigator.connection?.saveData);
const clips = [...document.querySelectorAll(".clip")].map((box) => ({ box, video: box.querySelector("video"), button: box.querySelector(".sound"), seen: false }));
const loop = document.querySelector(".loop");
const pause = document.getElementById("still");
let moving = !calm;
let loud = null;

/* A browser may refuse to play (battery saver, data saver): the still stays. */
const play = (video) => video.play()?.catch(() => {});

/* The clip as it runs by itself: silent, over and over, and only while it is in view. */
function rest(clip) {
  if (loud === clip) loud = null;
  clip.box.classList.remove("loud");
  clip.button.lastElementChild.textContent = "Play with sound";
  clip.video.muted = true;
  clip.video.loop = true;
  if (clip.seen && moving) play(clip.video);
  else clip.video.pause();
}

/* Once from the start with sound; one clip at a time. */
function sound(clip, from = 0) {
  if (loud && loud !== clip) rest(loud);
  loud = clip;
  clip.box.classList.add("loud");
  clip.button.lastElementChild.textContent = "Stop the sound";
  clip.video.loop = false;
  clip.video.muted = false;
  clip.video.currentTime = from;
  play(clip.video);
}

for (const clip of clips) {
  const { box, video, button } = clip;
  const toggle = () => (loud === clip ? rest(clip) : sound(clip));
  video.controls = false;
  video.muted = true;
  button.hidden = false;
  box.classList.add("live");
  button.addEventListener("click", toggle);
  video.addEventListener("click", toggle);
  video.addEventListener("ended", () => rest(clip));
}

const watch = new IntersectionObserver((entries) => {
  for (const entry of entries) {
    const clip = clips.find((c) => c.box === entry.target);
    clip.seen = entry.intersectionRatio >= 0.35;
    if (loud !== clip || entry.intersectionRatio < 0.1) rest(clip);
  }
}, { threshold: [0, 0.1, 0.35] });
clips.forEach((clip) => watch.observe(clip.box));

/* The title picture: the still stays under the video until that really plays. */
if (loop) {
  const header = document.querySelector(".top");
  let seen = true;
  header.classList.add("follow");
  const run = () => (seen && moving ? play(loop) : loop.pause());
  loop.addEventListener("playing", () => loop.classList.add("on"));
  new IntersectionObserver(([entry]) => {
    seen = entry.isIntersecting;
    header.classList.toggle("solid", entry.intersectionRatio < 0.35);
    run();
  }, { threshold: [0, 0.35] }).observe(loop.parentElement);

  const label = () => {
    pause.textContent = moving ? "Pause motion" : "Play motion";
    pause.setAttribute("aria-pressed", String(!moving));
  };
  pause.hidden = false;
  label();
  pause.addEventListener("click", () => {
    moving = !moving;
    label();
    run();
    clips.filter((clip) => clip !== loud).forEach(rest);
  });
}

/* The trailer, over the page. */
const player = document.getElementById("player");
if (player?.showModal) {
  const film = player.querySelector("video");
  document.getElementById("play").addEventListener("click", (event) => {
    event.preventDefault();
    if (loud) rest(loud);
    loop.pause();
    player.showModal();
    play(film);
  });
  player.addEventListener("click", (event) => event.target === player && player.close());
  player.addEventListener("close", () => {
    film.pause();
    if (moving) play(loop);
  });
}

/* The pass and the picture of its sound: a line follows the clip, and a click goes to that moment. */
const strip = document.getElementById("strip");
if (strip) {
  const clip = clips.find((c) => strip.parentElement.contains(c.box));
  const head = strip.querySelector(".head");
  head.hidden = false;
  const follow = () => {
    head.style.left = `${(100 * clip.video.currentTime) / (clip.video.duration || 1)}%`;
    if (!clip.video.paused) requestAnimationFrame(follow);
  };
  clip.video.addEventListener("playing", follow);
  clip.video.addEventListener("seeked", follow);
  strip.addEventListener("click", (event) => {
    const box = strip.getBoundingClientRect();
    if (clip.video.duration) sound(clip, ((event.clientX - box.left) / box.width) * clip.video.duration);
    else sound(clip);
  });
}
