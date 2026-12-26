(() => {
  const { clipboard } = navigator;
  const write = clipboard.writeText.bind(clipboard);
  clipboard.writeText = async (text) => {
    await write(text);
    await fetch("/faked/copied", { method: "POST", body: text });
  };
})();
