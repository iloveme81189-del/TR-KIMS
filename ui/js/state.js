/**
 * KIMS TariffAI — State Manager
 * ui/js/state.js
 * Central application state — shared across all JS modules
 */

const State = (() => {
  let _config = null;

  const _state = {
    model:        'gemini-1.5-flash',
    user:         { name: 'GM - Hari Kumar', id: 'KIMS-GM-001', role: 'General Manager · All Units', unit: 'All Units' },
    apiKey:       localStorage.getItem('kims_api_key')      || '',
    driveFolder:  localStorage.getItem('kims_drive_folder') || '',
    hospitalName: localStorage.getItem('kims_hospital')     || 'TR-KIMS Hospital',
    files:        [],         // attached local files
    loadedTariffs:[],         // tariff objects loaded into session
    messages:     [],         // chat history [{role, content, ts}]
    isRecording:  false,
    recognition:  null,
    selectedTariffIds: new Set(),
  };

  // Load config.json from ui/json/
  async function loadConfig() {
    if (_config) return _config;
    try {
      const res = await fetch('ui/json/config.json');
      _config = await res.json();
      // Override state from config defaults
      if (!_state.apiKey && _config.ai?.default_model) {
        _state.model = _config.ai.default_model;
      }
    } catch (e) {
      console.warn('Config load failed, using defaults:', e);
      _config = {};
    }
    return _config;
  }

  function get(key)        { return _state[key]; }
  function set(key, value) { _state[key] = value; }
  function getConfig()     { return _config; }

  function pushMessage(role, content) {
    _state.messages.push({ role, content, ts: Date.now() });
    // Keep last 50 messages in memory
    if (_state.messages.length > 50) _state.messages.shift();
  }

  function clearSession() {
    _state.messages     = [];
    _state.files        = [];
    _state.loadedTariffs = [];
    _state.selectedTariffIds.clear();
  }

  function persistUser() {
    localStorage.setItem('kims_api_key',     _state.apiKey);
    localStorage.setItem('kims_drive_folder',_state.driveFolder);
    localStorage.setItem('kims_hospital',    _state.hospitalName);
  }

  return { get, set, getConfig, loadConfig, pushMessage, clearSession, persistUser };
})();

window.State = State;
