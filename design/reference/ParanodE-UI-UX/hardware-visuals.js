const moduleVisualBase = hardware;
hardware = function (name) {
  if (!["Resistor", "LED", "Battery", "Button"].includes(name))
    return moduleVisualBase(name);
  const body =
    name === "Resistor"
      ? '<path d="M12 58H45M155 58H188" stroke="#b9bdb2" stroke-width="4"/><rect x="45" y="39" width="110" height="38" rx="15" fill="#c8b48c"/><path d="M67 40v36M80 40v36M108 40v36M138 40v36" stroke="#6b3e24" stroke-width="7"/>'
      : name === "LED"
      ? '<path d="M78 79V110M121 79V110" stroke="#adb4a8" stroke-width="4"/><path d="M68 78V47a32 32 0 0164 0v31Z" fill="#768e30" stroke="#b5ff00" stroke-width="2"/><path d="M77 65V47q0-17 17-20" fill="none" stroke="#d2ec9a" stroke-width="4"/>'
      : name === "Battery"
      ? '<rect x="40" y="23" width="120" height="70" rx="9" fill="#2b3431" stroke="#9aa48b"/><rect x="85" y="14" width="30" height="10" fill="#c6cbbf"/><text x="65" y="66" fill="#b5ff00" font-size="30">+</text><text x="117" y="66" fill="white" font-size="30">−</text>'
      : '<rect x="50" y="25" width="100" height="70" rx="5" fill="#707a70"/><circle cx="100" cy="60" r="24" fill="#181c17" stroke="#b1baaa"/><path d="M55 95v15M145 95v15" stroke="#b8bdac" stroke-width="4"/>';
  return (
    '<svg class="hardware" viewBox="0 0 200 115" role="img" aria-label="' +
    name +
    ' conceptual component">' +
    body +
    "</svg>"
  );
};
