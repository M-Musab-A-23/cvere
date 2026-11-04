import { useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";
import Field from "../../components/Field.jsx";
import { Loading } from "../../components/Spinner.jsx";
import { api } from "../../api.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { formatDate } from "../../utils/format.js";
import useLoad from "../../utils/useLoad.js";

export const ROLES = [
  ["admin", "Admin"],
  ["recruiter", "Recruiter"],
  ["interviewer", "Interviewer"],
];

const EMPTY = { email: "", full_name: "", role: "recruiter" };

function OnePassword({ secret, onDone }) {
  return (
    <Alert variant="success" title={`Password for ${secret.full_name}`}>
      <p>
        This is the only time it is shown. Give it to {secret.email} in person or over a private
        channel. They must change it when they first sign in.
      </p>
      <p>
        <code data-testid="one-time-password">{secret.one_time_password}</code>
      </p>
      <Button variant="secondary" small onClick={onDone}>
        I have copied it
      </Button>
    </Alert>
  );
}

export default function Users() {
  const { user: me } = useAuth();
  const { data: users, error, loading, reload } = useLoad(() => api.users(), []);
  const [form, setForm] = useState(EMPTY);
  const [secret, setSecret] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [busy, setBusy] = useState(null);

  async function run(name, fn) {
    setActionError(null);
    setBusy(name);
    try {
      return await fn();
    } catch (err) {
      setActionError(err.message);
      return null;
    } finally {
      setBusy(null);
    }
  }

  async function create(event) {
    event.preventDefault();
    const created = await run("create", () => api.createUser({ ...form, email: form.email.trim() }));
    if (created) {
      setSecret(created);
      setForm(EMPTY);
      reload();
    }
  }

  async function reset(user) {
    const result = await run(`reset-${user.id}`, () => api.resetPassword(user.id));
    if (result) setSecret(result);
  }

  const change = (name, fn) => async () => {
    if (await run(name, fn)) reload();
  };

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Users</h1>
      </div>
      {actionError && <Alert variant="error">{actionError}</Alert>}
      {secret && <OnePassword secret={secret} onDone={() => setSecret(null)} />}

      <section className="card" aria-labelledby="new-user-heading">
        <h2 id="new-user-heading">New user</h2>
        <form className="inline-form" onSubmit={create}>
          <Field
            label="Full name"
            required
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            maxLength={200}
          />
          <Field
            label="Email"
            type="email"
            required
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
          <Field
            as="select"
            label="Role"
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value })}
          >
            {ROLES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Field>
          <Button type="submit" busy={busy === "create"} disabled={!form.full_name.trim() || !form.email.trim()}>
            Create user
          </Button>
        </form>
        <p className="muted">A one-time password is generated and shown once.</p>
      </section>

      {error && <Alert variant="error">{error.message}</Alert>}
      {loading && !users && <Loading />}
      {users && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Email</th>
                <th scope="col">Role</th>
                <th scope="col">Status</th>
                <th scope="col">Last sign-in</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((user) => {
                const self = user.id === me.id;
                return (
                  <tr key={user.id}>
                    <td>{user.full_name}</td>
                    <td>{user.email}</td>
                    <td>
                      <select
                        aria-label={`Role of ${user.full_name}`}
                        value={user.role}
                        disabled={busy !== null}
                        onChange={(e) =>
                          change(`role-${user.id}`, () => api.changeRole(user.id, e.target.value))()
                        }
                      >
                        {ROLES.map(([value, label]) => (
                          <option key={value} value={value}>
                            {label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td>
                      {user.is_active ? (
                        <span className="badge badge--ok">Active</span>
                      ) : (
                        <span className="badge badge--danger">Deactivated</span>
                      )}
                      {user.must_change_password && <span className="badge badge--warn">Password not changed</span>}
                    </td>
                    <td>{user.last_login_at ? formatDate(user.last_login_at) : "Never"}</td>
                    <td>
                      <div className="btn-row">
                        {user.is_active ? (
                          <Button
                            variant="danger"
                            small
                            disabled={self || busy !== null}
                            title={self ? "You cannot deactivate yourself" : undefined}
                            onClick={change(`off-${user.id}`, () => api.deactivateUser(user.id))}
                          >
                            Deactivate
                          </Button>
                        ) : (
                          <Button
                            variant="secondary"
                            small
                            disabled={busy !== null}
                            onClick={change(`on-${user.id}`, () => api.reactivateUser(user.id))}
                          >
                            Reactivate
                          </Button>
                        )}
                        <Button variant="secondary" small disabled={busy !== null} onClick={() => reset(user)}>
                          Reset password
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
