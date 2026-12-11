async function start() {
  const indexURL = new URL('runtime/', self.location.href).href;
  importScripts(indexURL + 'pyodide.js');
  const py = await loadPyodide({indexURL});
  await py.loadPackage('pandas');
  const inputs = await fetch('application.zip');
  if (!inputs.ok) throw new Error('Cannot load the roadshow package.');
  py.unpackArchive(await inputs.arrayBuffer(), 'zip', {extractDir:'/roadshow'});
  return py.runPython(`
import sys
sys.path.insert(0, '/roadshow/trading_demo')
from online_demo import create_dispatch
dispatch = create_dispatch()
def handle(path):
    body, _, status = dispatch(path)
    if status >= 400:
        import json
        raise ValueError(json.loads(body)['error'])
    return body
handle
`);
}
let ready;
self.onmessage = async ({data: {id, path}}) => {
  try {
    ready ||= start();
    const handle = await ready;
    self.postMessage({id, result: JSON.parse(handle(path))});
  } catch (error) {
    self.postMessage({id, error: String(error.message || error)});
  }
};
