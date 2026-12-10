import React, { useState } from 'react';
import { CircleAlert, ArrowUpRight } from 'lucide-react';
import AuthLayout from '../layout/AuthLayout';
import { authService } from '../../services/api';

export default function ResidentLogin({ onBack, onSuccess, onRegister }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const res = await authService.login(email, password);
      if (res.user.role !== 'user') {
        throw new Error('Please use the admin login for an administrator account.');
      }
      localStorage.setItem('cb_session', res.access_token);
      onSuccess();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout
      eyebrow="Resident access"
      title={
        <>
          Welcome back,
          <br />
          <em>neighbour.</em>
        </>
      }
      description="Log in to follow your reports and help keep your corner of Bengaluru visible."
      onBack={onBack}
    >
      <form className="auth-form" onSubmit={handleSubmit}>
        <label>
          Email address
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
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

        <button className="button-primary full-width" disabled={loading}>
          {loading ? (
            'Signing in...'
          ) : (
            <>
              Sign in <ArrowUpRight size={16} />
            </>
          )}
        </button>
      </form>

      <div className="auth-switch">
        New to Clean Bengaluru?{' '}
        <button onClick={onRegister}>Create an account</button>
      </div>
    </AuthLayout>
  );
}
