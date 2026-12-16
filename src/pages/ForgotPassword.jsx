import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, Bot, Info, Mail, Send } from 'lucide-react'
import AuthLayout from '../components/AuthLayout'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')

  const submit = (e) => {
    e.preventDefault()
    if (!email.includes('@')) {
      setError('Enter the email registered on your account.')
      return
    }
    setError('Password reset email is not configured. Contact your administrator to restore access.')
  }

  return (
    <AuthLayout art="forgot">
      <Link to="/login" className="back"><ArrowLeft size={16} /> Back to sign in</Link>
      <form className="auth-card" onSubmit={submit}>
        <div className="center-brand"><Bot /> BugHound</div>
        <h2>Reset access</h2>
        <p className="sub">Password email is off for this workspace. An administrator has to set a new password.</p>
        <div className="field">
          <label><Mail size={14} /> Email Address</label>
          <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Enter your registered email" />
        </div>
        {error && <p className="hint" style={{ color: '#dc2626' }}>{error}</p>}
        <button className="btn btn-primary btn-block" type="submit"><Send size={16} /> Continue</button>
        <div className="info-box"><Info size={16} /> Ask an administrator. Don’t send your password by email.</div>
      </form>
    </AuthLayout>
  )
}
