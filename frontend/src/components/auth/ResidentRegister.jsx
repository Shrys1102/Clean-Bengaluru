import React, { useState } from 'react';
import { CircleAlert, ArrowUpRight } from 'lucide-react';
import AuthLayout from '../layout/AuthLayout';
import { authService } from '../../services/api';

export default function ResidentRegister({ onBack, onSuccess, onLogin }) {
  const [formData, setFormData] = useState({
    full_name: '',
    email: '',
    phone: '',
    password: ''
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const res = await authService.register(formData);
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
      eyebrow="Create your resident account"
      title={
        <>
          Make your
          <br />
          <em>signal count.</em>
        </>
      }
      description="Create an account to submit reports, keep your contact details private, and follow every response."
      onBack={onBack}
    >
      <form className="auth-form" onSubmit={handleSubmit}>
        <label>
          Full name
          <input
            name="full_name"
            required
            minLength={2}
            value={formData.full_name}
            onChange={handleChange}
            placeholder="Your name"
          />
        </label>

        <label>
          Email address
          <input
            name="email"
            type="email"
            required
            value={formData.email}
            onChange={handleChange}
            placeholder="you@example.com"
          />
        </label>

        <label>
          Phone number <span className="optional-label">optional</span>
          <input
            name="phone"
            value={formData.phone}
            onChange={handleChange}
            placeholder="+91 98••• ••421"
          />
        </label>

        <label>
          Password
          <input
            name="password"
            type="password"
            minLength={8}
            required
            value={formData.password}
            onChange={handleChange}
            placeholder="At least 8 characters"
          />
        </label>

        {error && (
          <div className="form-error">
            <CircleAlert size={15} /> {error}
          </div>
        )}

        <button className="button-primary full-width" disabled={loading}>
          {loading ? (
            'Creating account...'
          ) : (
            <>
              Create account <ArrowUpRight size={16} />
            </>
          )}
        </button>
      </form>

      <div className="auth-switch">
        Already have an account?{' '}
        <button onClick={onLogin}>Sign in</button>
      </div>
    </AuthLayout>
  );
}
