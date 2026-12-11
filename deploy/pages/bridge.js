// On Pages, run the same Python handler in a worker so the interface stays responsive.
(() => {
  const worker = new Worker(new URL('worker.js', document.baseURI));
  const pending = new Map();
  let nextId = 0;
  let failure;
  worker.onmessage = ({data: {id, result, error}}) => {
    const callback = pending.get(id);
    if (!callback) return;
    pending.delete(id);
    if (error) callback.reject(new Error(error));
    else callback.resolve(result);
  };
  worker.onerror = event => {
    failure = new Error(event.message || 'Could not load the calculation engine. Reload the page to retry.');
    for (const callback of pending.values()) callback.reject(failure);
    pending.clear();
  };
  document.getElementById('status').textContent = 'Loading calculation engine… 正在加载计算引擎';
  window.roadshowRequest = path => new Promise((resolve, reject) => {
    if (failure) return reject(failure);
    const id = ++nextId;
    pending.set(id, {resolve, reject});
    worker.postMessage({id, path});
  });
})();
