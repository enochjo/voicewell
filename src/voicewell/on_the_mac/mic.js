(() => {
  let tone = null;
  const getUserMedia = async () => {
    if (tone === null) {
      tone = new AudioContext().createOscillator();
      tone.start();
    }
    await tone.context.resume();
    const heard = tone.context.createMediaStreamDestination();
    tone.connect(heard);
    return heard.stream;
  };
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia } });
})();
