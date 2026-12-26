// Page-local disclosure preferences. Store both true and false by stable key;
// the default is only used for a disclosure that has never been rendered.
export function createDisclosureState() {
  const states = new Map();
  return {
    remember(key, element) {
      if (key && element) states.set(key, element.open === true);
    },
    resolve(key, defaultOpen = false) {
      return states.get(key) ?? Boolean(defaultOpen);
    },
  };
}
