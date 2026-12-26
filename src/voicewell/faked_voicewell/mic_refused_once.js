(() => {
  const { getUserMedia } = navigator.mediaDevices;
  navigator.mediaDevices.getUserMedia = () => {
    navigator.mediaDevices.getUserMedia = getUserMedia;
    return Promise.reject(new DOMException("The person refused the mic.", "NotAllowedError"));
  };
})();
