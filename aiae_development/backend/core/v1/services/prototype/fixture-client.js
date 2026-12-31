(() => {
  function request(op, value) {
    return new Promise((resolve, reject) => {
      const channel = new MessageChannel();
      const timer = setTimeout(() => {
        channel.port1.close();
        reject(new Error('Preview fixture host unavailable.'));
      }, 3000);
      channel.port1.onmessage = ({data}) => {
        clearTimeout(timer);
        channel.port1.close();
        if (data?.ok) resolve(data.value == null ? null : JSON.parse(data.value));
        else reject(new Error('Invalid preview fixture snapshot.'));
      };
      parent.postMessage({type:'aiae-fixture', op, value}, '*', [channel.port2]);
    });
  }
  Object.defineProperty(window, 'prototypeFixture', {value:Object.freeze({
    read:() => request('read'),
    save:value => request('save', JSON.stringify(value)),
  })});
})();
