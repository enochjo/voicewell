(() => {
  const { getUserMedia } = navigator.mediaDevices;
  navigator.mediaDevices.getUserMedia = async () => {
    navigator.mediaDevices.getUserMedia = getUserMedia;
    throw new DOMException("The person refused the mic.", "NotAllowedError");
  };
})();
