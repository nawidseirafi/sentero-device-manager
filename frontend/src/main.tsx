import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

type StatusCode = 'reserved' | 'production' | 'inventory' | 'assigned' | 'shipped' | 'active' | 'returned' | 'repair' | 'retired';

type CustomerMini = { id: number; name: string; customer_number?: string | null };
type Customer = CustomerMini & { email?: string | null; phone?: string | null; notes?: string | null; device_count: number; created_at: string; updated_at: string };
type Assignment = { id: number; customer_id: number; customer: CustomerMini; assigned_at: string; unassigned_at?: string | null; note?: string | null };
type Device = {
  id: number;
  serial_number: string;
  device_id?: string | null;
  setup_ssid: string;
  status: StatusCode;
  current_customer_id?: number | null;
  current_customer?: CustomerMini | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
  manufactured_at?: string | null;
  shipped_at?: string | null;
  activated_at?: string | null;
  retired_at?: string | null;
  assignments: Assignment[];
};
type DeviceList = { items: Device[]; total: number; next_serial_number: string; summary: Record<string, number> };

const statusLabels: Record<StatusCode, string> = {
  reserved: 'Reserviert',
  production: 'Produktion',
  inventory: 'Lager',
  assigned: 'Zugeordnet',
  shipped: 'Ausgeliefert',
  active: 'Aktiv',
  returned: 'Zurückgegeben',
  repair: 'Reparatur',
  retired: 'Ausgemustert',
};

const statuses = Object.keys(statusLabels) as StatusCode[];

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(errorMessageFromBody(body));
  }
  return response.json() as Promise<T>;
}

function errorMessageFromBody(body: unknown) {
  if (!body || typeof body !== 'object') return 'Aktion konnte nicht ausgeführt werden.';
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (!item || typeof item !== 'object') return String(item);
        const data = item as { msg?: unknown; loc?: unknown };
        const location = Array.isArray(data.loc) ? data.loc.filter((part) => part !== 'body').join('.') : '';
        const message = typeof data.msg === 'string' ? data.msg : JSON.stringify(item);
        return location ? `${location}: ${message}` : message;
      })
      .join(' ');
  }
  if (detail && typeof detail === 'object') return JSON.stringify(detail);
  return 'Aktion konnte nicht ausgeführt werden.';
}

function App() {
  const [view, setView] = useState<'devices' | 'customers' | 'production'>('devices');
  const [devices, setDevices] = useState<DeviceList | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedDevice, setSelectedDevice] = useState<Device | null>(null);
  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [missingUuid, setMissingUuid] = useState(false);
  const [missingCustomer, setMissingCustomer] = useState(false);
  const [toast, setToast] = useState('');
  const [error, setError] = useState('');
  const [newBoxOpen, setNewBoxOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [customerOpen, setCustomerOpen] = useState(false);

  async function load() {
    const query = new URLSearchParams();
    if (search) query.set('search', search);
    if (status) query.set('status', status);
    if (missingUuid) query.set('missing_device_id', 'true');
    if (missingCustomer) query.set('missing_customer', 'true');
    const [nextDevices, nextCustomers] = await Promise.all([
      request<DeviceList>(`/api/devices?${query}`),
      request<Customer[]>('/api/customers'),
    ]);
    setDevices(nextDevices);
    setCustomers(nextCustomers);
  }

  useEffect(() => {
    const timer = window.setTimeout(() => void load().catch(showError), 180);
    return () => window.clearTimeout(timer);
  }, [search, status, missingUuid, missingCustomer]);

  function flash(message: string) {
    setToast(message);
    window.setTimeout(() => setToast(''), 1800);
  }

  function showError(err: unknown) {
    setError(err instanceof Error ? err.message : 'Aktion fehlgeschlagen.');
  }

  async function openDevice(id: number) {
    try {
      setSelectedDevice(await request<Device>(`/api/devices/${id}`));
    } catch (err) {
      showError(err);
    }
  }

  async function openCustomer(id: number) {
    try {
      setSelectedCustomer(await request<Customer>(`/api/customers/${id}`));
    } catch (err) {
      showError(err);
    }
  }

  async function copy(value?: string | null) {
    if (!value) return;
    try {
      if (!navigator.clipboard?.writeText) throw new Error('clipboard');
      await navigator.clipboard.writeText(value);
      flash('Kopiert');
    } catch {
      showError(new Error('Konnte nicht automatisch kopiert werden.'));
    }
  }

  const summary = devices?.summary || {};
  const selectedCustomerDevices = useMemo(
    () => devices?.items.filter((device) => device.current_customer_id === selectedCustomer?.id) || [],
    [devices, selectedCustomer],
  );

  return (
    <main className="app">
      <nav className="topbar">
        <button className="brand" onClick={() => setView('devices')}>Sentero Device Manager</button>
        <div>
          <button className={view === 'devices' ? 'active' : ''} onClick={() => setView('devices')}>Geräte</button>
          <button className={view === 'customers' ? 'active' : ''} onClick={() => setView('customers')}>Kunden</button>
          <button className={view === 'production' ? 'active' : ''} onClick={() => setView('production')}>Produktion</button>
        </div>
      </nav>

      <section className="hero">
        <div>
          <h1>Sentero Devices</h1>
          <p>Zentrale Registry für Produktion, Support und Kundenzuordnung.</p>
        </div>
        <div className="actions">
          <button onClick={() => setImportOpen(true)}>Geräteidentität importieren</button>
          <button className="primary" onClick={() => setNewBoxOpen(true)}>+ Neue Box</button>
        </div>
      </section>

      <section className="metrics">
        <Metric label="Gesamt" value={summary.total || 0} />
        <Metric label="Aktiv" value={summary.active || 0} />
        <Metric label="Lager" value={summary.inventory || 0} />
        <Metric label="Ohne Geräte-ID" value={summary.missing_device_id || 0} />
      </section>

      {view === 'devices' && (
        <>
          <section className="filters">
            <input aria-label="Geräte suchen" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Seriennummer, Geräte-ID oder Kunde suchen …" />
            <select aria-label="Status filtern" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">Alle Status</option>
              {statuses.map((item) => <option key={item} value={item}>{statusLabels[item]}</option>)}
            </select>
            <label><input type="checkbox" checked={missingUuid} onChange={(e) => setMissingUuid(e.target.checked)} /> Ohne Geräte-ID</label>
            <label><input type="checkbox" checked={missingCustomer} onChange={(e) => setMissingCustomer(e.target.checked)} /> Ohne Kunde</label>
            <a className="ghost" href={`/api/export/devices.csv?${new URLSearchParams({ search, status, missing_device_id: String(missingUuid), missing_customer: String(missingCustomer) })}`}>CSV Export</a>
          </section>
          <DeviceTable devices={devices?.items || []} onOpen={openDevice} onCopy={copy} />
        </>
      )}

      {view === 'production' && (
        <section className="production">
          <p>Nächste Seriennummer</p>
          <strong>{devices?.next_serial_number || 'STB-00000001'}</strong>
          <button className="primary" onClick={() => setNewBoxOpen(true)}>Box anlegen</button>
          <code>sudo ./first-install.sh --serial {devices?.next_serial_number || 'STB-00000001'}</code>
          <button onClick={() => copy(`sudo ./first-install.sh --serial ${devices?.next_serial_number || 'STB-00000001'}`)}>Befehl kopieren</button>
        </section>
      )}

      {view === 'customers' && (
        <section className="customers">
          <div className="section-head"><h2>Kunden</h2><button onClick={() => setCustomerOpen(true)}>+ Kunde</button></div>
          {customers.map((customer) => (
            <button className="customer-row" key={customer.id} onClick={() => openCustomer(customer.id)}>
              <strong>{customer.name}</strong>
              <span>{customer.customer_number || 'Keine Kundennummer'}</span>
              <em>{customer.device_count} Geräte</em>
            </button>
          ))}
        </section>
      )}

      {selectedDevice && <DeviceDetail device={selectedDevice} customers={customers} onClose={() => setSelectedDevice(null)} onCopy={copy} onRefresh={async () => { await load(); await openDevice(selectedDevice.id); }} onDeleted={async () => { setSelectedDevice(null); await load(); flash('Gerät gelöscht'); }} onError={showError} />}
      {selectedCustomer && <CustomerDetail customer={selectedCustomer} devices={selectedCustomerDevices} onClose={() => setSelectedCustomer(null)} onCopy={copy} onRefresh={async () => { await load(); await openCustomer(selectedCustomer.id); }} onDeleted={async () => { setSelectedCustomer(null); await load(); flash('Kunde gelöscht'); }} onError={showError} />}
      {newBoxOpen && <NewBoxDialog nextSerial={devices?.next_serial_number || 'STB-00000001'} onClose={() => setNewBoxOpen(false)} onCreated={async (device) => { setNewBoxOpen(false); await load(); setSelectedDevice(device); flash('Gerät angelegt'); }} onError={showError} />}
      {importOpen && <ImportDialog onClose={() => setImportOpen(false)} onImported={async (device) => { setImportOpen(false); await load(); setSelectedDevice(device); flash('Geräte-ID gespeichert'); }} onError={showError} />}
      {customerOpen && <CustomerDialog onClose={() => setCustomerOpen(false)} onCreated={async () => { setCustomerOpen(false); await load(); flash('Kunde angelegt'); }} onError={showError} />}
      {toast && <div className="toast" role="status">{toast}</div>}
      {error && <div className="error" role="alert"><span>{error}</span><button onClick={() => setError('')}>Schließen</button></div>}
    </main>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong></div>;
}

function DeviceTable({ devices, onOpen, onCopy }: { devices: Device[]; onOpen: (id: number) => void; onCopy: (value?: string | null) => void }) {
  return (
    <section className="device-list">
      <div className="table-head"><span>Seriennummer</span><span>Kunde</span><span>Status</span><span>Geräte-ID</span><span>Erstellt</span><span>Aktionen</span></div>
      {devices.map((device) => (
        <article className="device-row" key={device.id} onClick={() => onOpen(device.id)}>
          <strong>{device.serial_number}</strong>
          <span>{device.current_customer?.name || 'Noch nicht zugeordnet'}</span>
          <Badge status={device.status} />
          <code>{device.device_id || 'Geräte-ID fehlt'}</code>
          <time>{formatDate(device.created_at)}</time>
          <div onClick={(event) => event.stopPropagation()}>
            <button aria-label={`${device.serial_number} kopieren`} onClick={() => onCopy(device.serial_number)}>Kopieren</button>
          </div>
        </article>
      ))}
      {!devices.length && <p className="empty">Keine Geräte gefunden.</p>}
    </section>
  );
}

function Badge({ status }: { status: StatusCode }) {
  return <span className={`badge ${status}`}>{statusLabels[status]}</span>;
}

function DeviceDetail({ device, customers, onClose, onCopy, onRefresh, onDeleted, onError }: { device: Device; customers: Customer[]; onClose: () => void; onCopy: (value?: string | null) => void; onRefresh: () => Promise<void>; onDeleted: () => Promise<void>; onError: (err: unknown) => void }) {
  const [serialNumber, setSerialNumber] = useState(device.serial_number);
  const [deviceId, setDeviceId] = useState(device.device_id || '');
  const [status, setStatus] = useState<StatusCode>(device.status);
  const [customerId, setCustomerId] = useState('');
  const [notes, setNotes] = useState(device.notes || '');
  const [manufacturedAt, setManufacturedAt] = useState(toDateInput(device.manufactured_at));
  const [shippedAt, setShippedAt] = useState(toDateInput(device.shipped_at));
  const [activatedAt, setActivatedAt] = useState(toDateInput(device.activated_at));
  const [retiredAt, setRetiredAt] = useState(toDateInput(device.retired_at));

  useEffect(() => {
    setSerialNumber(device.serial_number);
    setDeviceId(device.device_id || '');
    setStatus(device.status);
    setNotes(device.notes || '');
    setManufacturedAt(toDateInput(device.manufactured_at));
    setShippedAt(toDateInput(device.shipped_at));
    setActivatedAt(toDateInput(device.activated_at));
    setRetiredAt(toDateInput(device.retired_at));
  }, [device]);

  async function saveDevice() {
    try {
      await request<Device>(`/api/devices/${device.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          serial_number: serialNumber,
          device_id: deviceId.trim() || null,
          status,
          notes,
          manufactured_at: fromDateInput(manufacturedAt),
          shipped_at: fromDateInput(shippedAt),
          activated_at: fromDateInput(activatedAt),
          retired_at: fromDateInput(retiredAt),
        }),
      });
      await onRefresh();
    } catch (err) { onError(err); }
  }

  async function deleteDevice() {
    if (!window.confirm(`${device.serial_number} wirklich löschen? Die Zuordnungshistorie wird ebenfalls entfernt.`)) return;
    try {
      await request(`/api/devices/${device.id}`, { method: 'DELETE' });
      await onDeleted();
    } catch (err) { onError(err); }
  }

  async function assign() {
    if (!customerId) return;
    try {
      await request<Device>(`/api/devices/${device.id}/assign-customer`, { method: 'POST', body: JSON.stringify({ customer_id: Number(customerId) }) });
      setCustomerId('');
      await onRefresh();
    } catch (err) { onError(err); }
  }

  return (
    <div className="panel" role="dialog" aria-modal="true">
      <section>
        <button className="close" onClick={onClose} aria-label="Detailansicht schließen">×</button>
        <header className="detail-head"><div><h2>{device.serial_number}</h2><p>{device.current_customer?.name || 'Nicht zugeordnet'}</p></div><Badge status={device.status} /></header>
        <Divider title="Geräteidentität" />
        <div className="form-grid">
          <label>Seriennummer<input value={serialNumber} onChange={(e) => setSerialNumber(e.target.value)} /></label>
          <label>Geräte-ID<input value={deviceId} onChange={(e) => setDeviceId(e.target.value)} placeholder="UUID v4" /></label>
        </div>
        <div className="copy-row">
          <button onClick={() => onCopy(serialNumber)}>Seriennummer kopieren</button>
          {deviceId && <button onClick={() => onCopy(deviceId)}>Geräte-ID kopieren</button>}
        </div>
        <Field label="Setup-WLAN" value={device.setup_ssid} onCopy={onCopy} />
        <div className="label-block">
          <img src={`/api/devices/${device.id}/label.svg`} alt={`Geräteetikett für ${device.serial_number}`} />
          <div>
            <strong>Geräteetikett</strong>
            <span>{device.serial_number}</span>
            <span>{device.setup_ssid}</span>
            <div className="download-row">
              <a href={`/api/devices/${device.id}/label.svg`} download={`sentero-${device.serial_number}-label.svg`}>SVG herunterladen</a>
              <a href={`/api/devices/${device.id}/label.pdf`} download={`sentero-${device.serial_number}-label.pdf`}>PDF herunterladen</a>
            </div>
          </div>
        </div>
        <Divider title="Kundenzuordnung" />
        <div className="inline-form">
          <select value={customerId} onChange={(e) => setCustomerId(e.target.value)} aria-label="Kunde auswählen">
            <option value="">{device.current_customer?.name || 'Kunde auswählen'}</option>
            {customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name} {customer.customer_number ? `(${customer.customer_number})` : ''}</option>)}
          </select>
          <button onClick={assign}>Kunde zuordnen</button>
        </div>
        <Divider title="Gerätestatus" />
        <select value={status} onChange={(e) => setStatus(e.target.value as StatusCode)}>{statuses.map((item) => <option key={item} value={item}>{statusLabels[item]}</option>)}</select>
        <Divider title="Produktion" />
        <div className="facts">
          <Field label="Angelegt" value={formatDateTime(device.created_at)} />
          <label>Produziert<input type="date" value={manufacturedAt} onChange={(e) => setManufacturedAt(e.target.value)} /></label>
          <label>Ausgeliefert<input type="date" value={shippedAt} onChange={(e) => setShippedAt(e.target.value)} /></label>
          <label>Aktiviert<input type="date" value={activatedAt} onChange={(e) => setActivatedAt(e.target.value)} /></label>
          <label>Ausgemustert<input type="date" value={retiredAt} onChange={(e) => setRetiredAt(e.target.value)} /></label>
        </div>
        <Divider title="Historie" />
        {device.assignments.map((row) => <p className="history" key={row.id}><time>{formatDate(row.assigned_at)}</time> {row.customer.name} zugeordnet {row.unassigned_at ? `bis ${formatDate(row.unassigned_at)}` : ''}</p>)}
        <Divider title="Notizen" />
        <textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Interne Notizen" />
        <div className="panel-actions">
          <button className="danger" onClick={deleteDevice}>Gerät löschen</button>
          <button className="primary" onClick={saveDevice}>Änderungen speichern</button>
        </div>
      </section>
    </div>
  );
}

function CustomerDetail({ customer, devices, onClose, onCopy, onRefresh, onDeleted, onError }: { customer: Customer; devices: Device[]; onClose: () => void; onCopy: (value?: string | null) => void; onRefresh: () => Promise<void>; onDeleted: () => Promise<void>; onError: (err: unknown) => void }) {
  const [name, setName] = useState(customer.name);
  const [customerNumber, setCustomerNumber] = useState(customer.customer_number || '');
  const [email, setEmail] = useState(customer.email || '');
  const [phone, setPhone] = useState(customer.phone || '');
  const [notes, setNotes] = useState(customer.notes || '');

  useEffect(() => {
    setName(customer.name);
    setCustomerNumber(customer.customer_number || '');
    setEmail(customer.email || '');
    setPhone(customer.phone || '');
    setNotes(customer.notes || '');
  }, [customer]);

  async function saveCustomer() {
    try {
      await request<Customer>(`/api/customers/${customer.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ name, customer_number: customerNumber || null, email: email || null, phone: phone || null, notes }),
      });
      await onRefresh();
    } catch (err) { onError(err); }
  }

  async function deleteCustomer() {
    if (!window.confirm(`${customer.name} wirklich löschen? Kunden mit zugeordneten Geräten können nicht gelöscht werden.`)) return;
    try {
      await request(`/api/customers/${customer.id}`, { method: 'DELETE' });
      await onDeleted();
    } catch (err) { onError(err); }
  }

  return (
    <div className="panel" role="dialog" aria-modal="true">
      <section>
        <button className="close" onClick={onClose} aria-label="Kundenansicht schließen">×</button>
        <header className="detail-head"><div><h2>{customer.name}</h2><p>{customer.customer_number || 'Keine Kundennummer'}</p></div></header>
        <Divider title="Kunde" />
        <div className="form-grid">
          <label>Name<input value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label>Kundennummer<input value={customerNumber} onChange={(e) => setCustomerNumber(e.target.value)} /></label>
          <label>E-Mail<input value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label>Telefon<input value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
        </div>
        {customerNumber && <button onClick={() => onCopy(customerNumber)}>Kundennummer kopieren</button>}
        <Divider title="Geräte" />
        {devices.map((device) => <p className="history" key={device.id}><strong>{device.serial_number}</strong> <Badge status={device.status} /></p>)}
        <Divider title="Notizen" />
        <textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Interne Notizen" />
        <div className="panel-actions">
          <button className="danger" onClick={deleteCustomer}>Kunde löschen</button>
          <button className="primary" onClick={saveCustomer}>Änderungen speichern</button>
        </div>
      </section>
    </div>
  );
}

function Field({ label, value, muted, onCopy }: { label: string; value?: string | null; muted?: boolean; onCopy?: (value?: string | null) => void }) {
  return <dl className="field"><dt>{label}</dt><dd className={muted ? 'muted' : ''}>{value || 'Nicht gesetzt'} {onCopy && <button onClick={() => onCopy(value)}>Kopieren</button>}</dd></dl>;
}

function Divider({ title }: { title: string }) {
  return <h3 className="divider">{title}</h3>;
}

function NewBoxDialog({ nextSerial, onClose, onCreated, onError }: { nextSerial: string; onClose: () => void; onCreated: (device: Device) => void; onError: (err: unknown) => void }) {
  const [serial, setSerial] = useState(nextSerial);
  const [notes, setNotes] = useState('');
  async function create() {
    try {
      onCreated(await request<Device>('/api/devices', { method: 'POST', body: JSON.stringify({ serial_number: serial, status: 'inventory', notes }) }));
    } catch (err) { onError(err); }
  }
  return <div className="panel" role="dialog" aria-modal="true"><section><button className="close" onClick={onClose}>×</button><h2>Neue Sentero Box</h2><label>Seriennummer<input value={serial} onChange={(e) => setSerial(e.target.value)} /></label><Field label="Geräte-ID" value="Noch nicht vorhanden" muted /><label>Notiz<textarea value={notes} onChange={(e) => setNotes(e.target.value)} /></label><button className="primary" onClick={create}>Box anlegen</button></section></div>;
}

function ImportDialog({ onClose, onImported, onError }: { onClose: () => void; onImported: (device: Device) => void; onError: (err: unknown) => void }) {
  const [raw, setRaw] = useState('');
  async function importIdentity() {
    try {
      const parsed = normalizeImportJson(JSON.parse(raw));
      onImported(await request<Device>('/api/devices/import-identity', { method: 'POST', body: JSON.stringify(parsed) }));
    } catch (err) { onError(err instanceof SyntaxError ? new Error('Import muss gültiges JSON enthalten.') : err); }
  }
  return <div className="panel" role="dialog" aria-modal="true"><section><button className="close" onClick={onClose}>×</button><h2>Geräteidentität importieren</h2><p className="hint">JSON von set-device-identity.py --show --json oder ein Geräteobjekt einfügen.</p><textarea className="json" value={raw} onChange={(e) => setRaw(e.target.value)} placeholder={'{\n  "serial_number": "STB-00000001",\n  "device_id": "e7d8d57c-899a-45e6-a752-7321871a6a68",\n  "setup_ssid": "Sentero-Setup-0001"\n}'} /><button className="primary" onClick={importIdentity}>Importieren</button></section></div>;
}

function CustomerDialog({ onClose, onCreated, onError }: { onClose: () => void; onCreated: () => void; onError: (err: unknown) => void }) {
  const [name, setName] = useState('');
  const [customerNumber, setCustomerNumber] = useState('');
  async function create() {
    try {
      await request<Customer>('/api/customers', { method: 'POST', body: JSON.stringify({ name, customer_number: customerNumber }) });
      onCreated();
    } catch (err) { onError(err); }
  }
  return <div className="panel" role="dialog" aria-modal="true"><section><button className="close" onClick={onClose}>×</button><h2>Neuer Kunde</h2><label>Name<input value={name} onChange={(e) => setName(e.target.value)} /></label><label>Kundennummer<input value={customerNumber} onChange={(e) => setCustomerNumber(e.target.value)} /></label><button className="primary" onClick={create}>Kunde anlegen</button></section></div>;
}

function formatDate(value?: string | null) {
  return value ? new Date(value).toLocaleDateString('de-DE') : 'Nicht gesetzt';
}

function formatDateTime(value?: string | null) {
  return value ? new Date(value).toLocaleString('de-DE') : 'Nicht gesetzt';
}

function toDateInput(value?: string | null) {
  if (!value) return '';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return '';
  return parsed.toISOString().slice(0, 10);
}

function fromDateInput(value: string) {
  return value ? `${value}T00:00:00.000Z` : null;
}

function normalizeImportJson(value: unknown) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('Import muss ein JSON-Objekt sein.');
  }
  return value;
}

createRoot(document.getElementById('root')!).render(<App />);
