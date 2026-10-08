import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CheckCircle, XCircle, Edit3, Save, X, ShieldCheck,
  Download, Upload, Trash2, AlertTriangle, Database,
} from 'lucide-react';
import {
  INDIAN_STATES, COMPANY_TYPES, INDUSTRY_SECTORS,
  EMPLOYEE_RANGES, TURNOVER_RANGES, COMPLIANCE_CATEGORIES,
} from '../data/referenceData';
import {
  getProfile, updateProfile, exportLocalData, importLocalData,
  eraseAllLocalData, getSetting,
} from '../database/localDb';
import { syncPublicData } from '../services/sync';
import { FORBIDDEN_PROFILE_FIELDS, ALLOWED_PROFILE_FIELDS } from '../api/privacy';
import './ProfilePage.css';

const YesNo = ({ value }) =>
  value ? (
    <span className="reg-yes"><CheckCircle size={14} /> Yes</span>
  ) : (
    <span className="reg-no"><XCircle size={14} /> No</span>
  );

const shortType = (t = '') => {
  const m = t.match(/\(([^)]+)\)/);
  return m ? m[1] : t;
};

export default function ProfilePage() {
  const navigate = useNavigate();
  const [profile, setProfile] = useState(null);
  const [draft, setDraft] = useState(null);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [rulebookMeta, setRulebookMeta] = useState(null);
  const [confirmErase, setConfirmErase] = useState(false);

  useEffect(() => {
    (async () => {
      setProfile(await getProfile());
      setRulebookMeta(await getSetting('rulebook_meta'));
    })();
  }, []);

  const startEdit = () => {
    setDraft({ ...profile });
    setEditing(true);
    setNotice(null);
  };

  const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }));

  /*
     Saving a profile change re-runs the rule engine, because a change of
     entity type, turnover band or licence status changes which obligations
     apply. Items that no longer match become "not applicable" rather than
     disappearing, so the user can see that something stopped applying.
  */
  const save = async () => {
    setBusy(true);
    try {
      const next = await updateProfile(draft);
      setProfile(next);
      setEditing(false);
      const report = await syncPublicData(() => {});
      setNotice({
        kind: 'ok',
        text: report.engine?.ran
          ? `Profile updated. ${report.engine.added} new action${report.engine.added === 1 ? '' : 's'} added, ${report.engine.retired} no longer applicable.`
          : 'Profile updated on this device.',
      });
    } catch (err) {
      setNotice({ kind: 'err', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const doExport = async () => {
    const data = await exportLocalData();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `normify-profile-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
    setNotice({
      kind: 'ok',
      text: 'Exported. This file contains your company details, so store it somewhere you trust.',
    });
  };

  const doImport = async (file) => {
    setBusy(true);
    try {
      const payload = JSON.parse(await file.text());
      await importLocalData(payload);
      setProfile(await getProfile());
      await syncPublicData(() => {});
      setNotice({ kind: 'ok', text: 'Imported and checklist regenerated on this device.' });
    } catch (err) {
      setNotice({ kind: 'err', text: `Import failed: ${err.message}` });
    } finally {
      setBusy(false);
    }
  };

  const doErase = async () => {
    await eraseAllLocalData();
    navigate('/register', { replace: true });
  };

  if (!profile) {
    return (
      <div className="profile-page">
        <div className="page-header">
          <h1 className="page-title">My Profile</h1>
          <p className="page-subtitle">Reading from this device...</p>
        </div>
      </div>
    );
  }

  const view = editing ? draft : profile;
  const trackedIds = new Set(profile.categories ?? []);

  return (
    <div className="profile-page">
      <div className="page-header">
        <h1 className="page-title">My Profile</h1>
        <p className="page-subtitle">
          Stored only in this browser. Never transmitted to the Normify server.
        </p>
      </div>

      {notice && (
        <div className={`banner ${notice.kind === 'ok' ? 'banner-ok' : 'banner-warn'}`}>
          {notice.kind === 'ok' ? <CheckCircle size={16} /> : <AlertTriangle size={16} />}
          <span>{notice.text}</span>
        </div>
      )}

      <div className="profile-grid">
        {/* ---- Account ---- */}
        <div className="card profile-card">
          <h2 className="profile-card-heading">Local Setup</h2>
          <div className="profile-avatar-section">
            <div className="profile-avatar-large">
              {(profile.fullName || profile.companyName || 'N')
                .split(' ')
                .map((w) => w[0])
                .slice(0, 2)
                .join('')
                .toUpperCase()}
            </div>
            <div>
              <h3 className="profile-name">{profile.fullName || 'Not provided'}</h3>
              <p className="profile-email">{profile.email || 'No email stored'}</p>
            </div>
          </div>

          <div className="profile-field">
            <span className="field-label">Set up on</span>
            <span className="field-value">
              {profile.onboarded_at
                ? new Date(profile.onboarded_at).toLocaleDateString('en-IN', {
                    day: 'numeric', month: 'long', year: 'numeric',
                  })
                : 'Unknown'}
            </span>
          </div>
          <div className="profile-field">
            <span className="field-label">Email digests</span>
            <span className="field-value"><YesNo value={profile.emailOptIn} /></span>
          </div>
          <div className="profile-field">
            <span className="field-label">Alert frequency</span>
            <span className="field-value">
              <span className="badge badge-info">{profile.alertFrequency}</span>
            </span>
          </div>
          <div className="profile-field">
            <span className="field-label">Language</span>
            <span className="field-value">{profile.language}</span>
          </div>
          {rulebookMeta && (
            <div className="profile-field">
              <span className="field-label">Rulebook version</span>
              <span className="field-value">
                v{rulebookMeta.version} ({rulebookMeta.vertical})
              </span>
            </div>
          )}
        </div>

        {/* ---- Company ---- */}
        <div className="card profile-card">
          <h2 className="profile-card-heading">Company Profile</h2>

          {editing ? (
            <div className="edit-grid">
              <label>Company name
                <input className="input-field" value={view.companyName ?? ''}
                  onChange={(e) => set('companyName', e.target.value)} />
              </label>
              <label>Company type
                <select className="input-field" value={view.companyType ?? ''}
                  onChange={(e) => set('companyType', e.target.value)}>
                  {COMPANY_TYPES.map((t) => <option key={t}>{t}</option>)}
                </select>
              </label>
              <label>State
                <select className="input-field" value={view.state ?? ''}
                  onChange={(e) => set('state', e.target.value)}>
                  {INDIAN_STATES.map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
              <label>Year of incorporation
                <input className="input-field" type="number" value={view.yearOfIncorporation ?? ''}
                  onChange={(e) => set('yearOfIncorporation', e.target.value)} />
              </label>
              <label>Industry
                <select className="input-field" value={view.industry ?? ''}
                  onChange={(e) => set('industry', e.target.value)}>
                  {INDUSTRY_SECTORS.map((i) => <option key={i}>{i}</option>)}
                </select>
              </label>
              <label>Employee range
                <select className="input-field" value={view.employeeRange ?? ''}
                  onChange={(e) => set('employeeRange', e.target.value)}>
                  {EMPLOYEE_RANGES.map((r) => <option key={r}>{r}</option>)}
                </select>
              </label>
              <label>Turnover range
                <select className="input-field" value={view.turnoverRange ?? ''}
                  onChange={(e) => set('turnoverRange', e.target.value)}>
                  {TURNOVER_RANGES.map((r) => <option key={r}>{r}</option>)}
                </select>
              </label>
              <label>FSSAI licence expiry
                <input className="input-field" type="date" value={view.fssaiLicenceExpiry ?? ''}
                  onChange={(e) => set('fssaiLicenceExpiry', e.target.value)} />
              </label>

              <div className="edit-toggles">
                {[
                  ['hasGST', 'GST registered'],
                  ['hasFSSAI', 'Holds an FSSAI licence'],
                  ['hasImportExport', 'Imports or exports food'],
                ].map(([key, label]) => (
                  <label key={key} className="edit-toggle">
                    <input type="checkbox" checked={Boolean(view[key])}
                      onChange={(e) => set(key, e.target.checked)} />
                    {label}
                  </label>
                ))}
              </div>

              <div className="edit-actions">
                <button className="btn btn-primary btn-sm" onClick={save} disabled={busy}>
                  <Save size={14} /> {busy ? 'Saving...' : 'Save and re-run engine'}
                </button>
                <button className="btn btn-ghost btn-sm" onClick={() => setEditing(false)}>
                  <X size={14} /> Cancel
                </button>
              </div>
            </div>
          ) : (
            <>
              {[
                ['Company name', profile.companyName || 'Not provided'],
                ['Company type', profile.companyType],
                ['State', profile.state],
                ['Year of incorporation', profile.yearOfIncorporation || 'Not provided'],
                ['Industry', profile.industry],
                ['Employee range', profile.employeeRange],
                ['Turnover range', profile.turnoverRange],
                ['CIN', profile.cin || 'Not provided'],
                ['GSTIN', profile.gstin || 'Not provided'],
                ['FSSAI licence expiry', profile.fssaiLicenceExpiry || 'Not provided'],
              ].map(([label, value]) => (
                <div className="profile-field" key={label}>
                  <span className="field-label">{label}</span>
                  <span className="field-value">{value}</span>
                </div>
              ))}

              <div className="profile-field">
                <span className="field-label">GST registered</span>
                <span className="field-value"><YesNo value={profile.hasGST} /></span>
              </div>
              <div className="profile-field">
                <span className="field-label">FSSAI licence</span>
                <span className="field-value"><YesNo value={profile.hasFSSAI} /></span>
              </div>
              <div className="profile-field">
                <span className="field-label">Import / export</span>
                <span className="field-value"><YesNo value={profile.hasImportExport} /></span>
              </div>

              <button className="btn btn-primary btn-sm" style={{ marginTop: 16 }} onClick={startEdit}>
                <Edit3 size={14} /> Edit Company Profile
              </button>
            </>
          )}
        </div>
      </div>

      {/* ---- What leaves the device ---- */}
      <div className="card privacy-section">
        <h2 className="profile-card-heading">
          <ShieldCheck size={18} /> What Leaves This Device
        </h2>
        <p className="privacy-lede">
          Normify makes two kinds of outbound request: a download of the public
          circulars feed and rulebook, identical for every user, and an optional
          summarisation call. Only the fields on the left are ever included in
          that call, and a check runs before every request that blocks it
          outright if any field on the right appears.
        </p>
        <div className="privacy-cols">
          <div>
            <h4>Can be sent (category data)</h4>
            <ul className="allow-list">
              {ALLOWED_PROFILE_FIELDS.map((f) => <li key={f}><code>{f}</code></li>)}
            </ul>
          </div>
          <div>
            <h4>Never sent (identifying data)</h4>
            <ul className="deny-list">
              {FORBIDDEN_PROFILE_FIELDS.map((f) => <li key={f}><code>{f}</code></li>)}
            </ul>
          </div>
        </div>
      </div>

      {/* ---- Tracked categories ---- */}
      <div className="card tracked-section">
        <h2 className="profile-card-heading">Compliance Categories You're Tracking</h2>
        <div className="tracked-grid">
          {COMPLIANCE_CATEGORIES.map((cat) => {
            const active = trackedIds.has(cat.id);
            return (
              <span key={cat.id} className={`tracked-pill ${active ? 'active' : 'inactive'}`}>
                {active && <CheckCircle size={14} />}
                {cat.label}
              </span>
            );
          })}
        </div>
      </div>

      {/* ---- Local data control ---- */}
      <div className="card data-section">
        <h2 className="profile-card-heading">
          <Database size={18} /> Your Local Data
        </h2>
        <p className="privacy-lede">
          Because nothing was ever uploaded, you control all of it from here.
          Export moves your profile and checklist to another device; erasing is
          immediate and complete, with no server-side copy to request deletion of.
        </p>
        <div className="data-actions">
          <button className="btn btn-ghost btn-sm" onClick={doExport}>
            <Download size={14} /> Export my data
          </button>
          <label className="btn btn-ghost btn-sm">
            <Upload size={14} /> Import from a file
            <input
              type="file"
              accept="application/json"
              style={{ display: 'none' }}
              onChange={(e) => e.target.files?.[0] && doImport(e.target.files[0])}
            />
          </label>
          {confirmErase ? (
            <span className="erase-confirm">
              <span>Erase everything on this device?</span>
              <button className="btn btn-sm btn-danger" onClick={doErase}>
                Yes, erase
              </button>
              <button className="btn btn-sm btn-ghost" onClick={() => setConfirmErase(false)}>
                Cancel
              </button>
            </span>
          ) : (
            <button className="btn btn-ghost btn-sm danger-text" onClick={() => setConfirmErase(true)}>
              <Trash2 size={14} /> Erase all local data
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
