import React, { useState } from 'react';
import { CircleAlert, ArrowUpRight, ShieldCheck } from 'lucide-react';
import AuthLayout from '../layout/AuthLayout';
import { authService } from '../../services/api';

export default function AdminLogin({ onBack, onSuccess }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const res = await authService.adminLogin(email, password);
      localStorage.setItem('cb_admin_session', res.access_token);
      onSuccess();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout
      eyebrow="Restricted operations access"
      title={
        <>
          The city,
          <br />
          <em>in focus.</em>
        </>
      }
      description="This area is for verified ward and municipal operations teams only."
      onBack={onBack}
    >
      <form className="auth-form" onSubmit={handleSubmit}>
        <label>
          Operations email
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="name@ward.bengaluru.gov.in"
          />
        </label>

        <label>
          Password
          <input
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Your password"
          />
        </label>

        {error && (
          <div className="form-error">
            <CircleAlert size={15} /> {error}
          </div>
        )}

        <button className="button-dark full-width" disabled={loading}>
          {loading ? (
            'Checking access...'
          ) : (
            <>
              Open operations console <ArrowUpRight size={16} />
            </>
          )}
        </button>
      </form>

      <div className="admin-security">
        <ShieldCheck size={17} />
        <span>Admin access is logged and protected by role permissions.</span>
      </div>
    </AuthLayout>
  );
}
