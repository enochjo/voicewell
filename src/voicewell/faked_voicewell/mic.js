(() => {
  const PITCH_HERTZ = 100;
  const SYLLABLE_SECONDS = 0.2;
  const LOUDNESSES = [0.9, 0.3, 0.6, 0.1, 0.7, 0.2, 0.2, 1, 0.4, 0.8, 0.1, 0.5, 1, 0.1, 0.3, 0.6, 0.2, 0.9, 0.5, 0.1];
  const SPEECH_SECONDS = LOUDNESSES.length * SYLLABLE_SECONDS;
  let speech = null;
  const loudnessAt = (seconds) => {
    const syllables = seconds / SYLLABLE_SECONDS;
    const syllable = Math.floor(syllables);
    const [now, next] = [syllable, syllable + 1].map((each) => LOUDNESSES[each % LOUDNESSES.length]);
    return now + (next - now) * (syllables - syllable);
  };
  const spoken = (context) => {
    const sound = context.createBuffer(1, SPEECH_SECONDS * context.sampleRate, context.sampleRate);
    const samples = sound.getChannelData(0);
    for (let sample = 0; sample < samples.length; sample++) {
      const seconds = sample / context.sampleRate;
      samples[sample] = loudnessAt(seconds) * (2 * ((seconds * PITCH_HERTZ) % 1) - 1);
    }
    return sound;
  };
  const getUserMedia = async () => {
    if (speech === null) {
      const context = new AudioContext();
      speech = { context, sound: spoken(context) };
    }
    const { context, sound } = speech;
    await context.resume();
    const heard = context.createMediaStreamDestination();
    const voice = new AudioBufferSourceNode(context, { buffer: sound, loop: true });
    voice.connect(heard);
    voice.start(0, (Date.now() / 1000) % SPEECH_SECONDS);
    return heard.stream;
  };
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia } });
})();
