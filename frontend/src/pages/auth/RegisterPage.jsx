import { useEffect, useRef, useState } from "react";
import { Navigate, useNavigate, useParams, Link } from "react-router-dom";
import api from "../../api/axios";
import PasswordInput from "../../components/PasswordInput";
import AuthShell from "../../components/shell/AuthShell";
import AuthAlert from "../../components/shell/AuthAlert";
import Stepper from "../../components/shell/Stepper";
import PasswordStrength from "../../components/shell/PasswordStrength";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { CENTER_TYPES } from "../../constants/centerTypes";
import { REGULATORS } from "../../constants/regulators";
import { CNIC_PLACEHOLDER, formatCnicInput, isValidCnic } from "../../utils/cnic";

const ROLE_ENDPOINTS = {
  patient: "/auth/register",
  doctor: "/auth/register/doctor",
  medical_center: "/auth/register/medical-center",
};

function Field({ label, name, type = "text", placeholder, value, onChange, error, optional, autoComplete }) {
  const Input = type === "password" ? PasswordInput : "input";
  const id = `f-${name}`;
  return (
    <div>
      <label htmlFor={id} className="field-label">
        {label}
        {optional && <span className="ml-1.5 font-normal text-muted">(optional)</span>}
      </label>
      <Input
        id={id}
        type={type}
        name={name}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        autoComplete={autoComplete}
        aria-invalid={error ? "true" : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        className="field"
      />
      {error && <p id={`${id}-error`} className="field-error">{error}</p>}
    </div>
  );
}

// The patient form is three short steps. The checks stay in validate(); each step only
// reports the fields it shows.
const PATIENT_STEPS = ["Account", "Identity", "Emergency info"];
const STEP_FIELDS = [["name", "email", "password", "confirmPassword"], ["cnic", "date_of_birth"], []];

const ROLE_LABELS = {
  patient: "Patient",
  doctor: "Doctor",
  medical_center: "Hospital, clinic or lab",
};

function RegisterPage() {
  const navigate = useNavigate();
  const { role } = useParams();

  const [formData, setFormData] = useState({
    name: "",
    email: "",
    password: "",
    confirmPassword: "",
    specialization: "",
    license_number: "",
    address: "",
    center_type: "hospital",
    regulator: "",
    license_expires_at: "",
    date_of_birth: "",
    cnic: "",
    blood_group: "",
    gender: "",
    emergency_contact_name: "",
    emergency_contact_phone: "",
  });

  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState("");
  const [loading, setLoading] = useState(false);
  const [step, setStep] = useState(0);
  const stepHeadingRef = useRef(null);
  const stepChanged = useRef(false);
  const isPatient = role === "patient";
  const lastStep = isPatient ? PATIENT_STEPS.length - 1 : 0;

  // After Next or Back, move focus to the new step heading so keyboard and screen reader users land on it.
  useEffect(() => {
    if (stepChanged.current) {
      stepChanged.current = false;
      stepHeadingRef.current?.focus();
    }
  }, [step]);

  // ── Validation ──────────────────────────────────────
  const validate = () => {
    const e = {};

    if (!formData.name.trim()) e.name = "Full name is required.";
    else if (formData.name.trim().length < 2) e.name = "Name must be at least 2 characters.";

    if (!formData.email.trim()) e.email = "Email is required.";
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email)) e.email = "Enter a valid email address.";

    if (!formData.password) e.password = "Password is required.";
    else if (formData.password.length < 8) e.password = "Password must be at least 8 characters.";
    else if (!/(?=.*[A-Z])(?=.*[0-9])/.test(formData.password))
      e.password = "Password must contain at least one uppercase letter and one number.";

    if (role === "patient") {
      if (!isValidCnic(formData.cnic)) e.cnic = "Enter your 13-digit CNIC, B-Form or NICOP number.";
      if (!formData.date_of_birth) e.date_of_birth = "Date of birth is required.";
    }

    if (!formData.confirmPassword) e.confirmPassword = "Please confirm your password.";
    else if (formData.password !== formData.confirmPassword) e.confirmPassword = "Passwords do not match.";

    if (role === "doctor") {
      if (!formData.specialization.trim()) e.specialization = "Specialization is required.";
      if (!formData.license_number.trim()) e.license_number = "License number is required.";
    }

    if (role === "medical_center") {
      if (!formData.license_number.trim()) e.license_number = "License number is required.";
      if (!formData.address.trim()) e.address = "Address is required.";
      if (!formData.regulator) e.regulator = "Choose the regulator that licensed your center.";
      if (!formData.license_expires_at) e.license_expires_at = "Enter the date your licence is valid until.";
    }

    return e;
  };

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
    setErrors({ ...errors, [e.target.name]: "" });
    setServerError("");
  };

  const goTo = (n) => {
    stepChanged.current = true;
    setStep(n);
  };

  const goNext = () => {
    const all = validate();
    const here = {};
    STEP_FIELDS[step].forEach((k) => {
      if (all[k]) here[k] = all[k];
    });
    setErrors({ ...errors, ...here });
    if (Object.keys(here).length === 0) goTo(step + 1);
  };

  // ── Handle Submit ────────────────────────────────────
  const handleSubmit = async (e) => {
    e.preventDefault();
    if (step < lastStep) {
      goNext();
      return;
    }
    const validationErrors = validate();
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      if (isPatient) {
        const first = STEP_FIELDS.findIndex((fields) => fields.some((k) => validationErrors[k]));
        if (first >= 0 && first !== step) goTo(first);
      }
      return;
    }

    const payload = { name: formData.name, email: formData.email, password: formData.password };
    if (role === "patient") {
      payload.cnic = formData.cnic;
      payload.date_of_birth = formData.date_of_birth;
      if (formData.blood_group) payload.blood_group = formData.blood_group;
      if (formData.gender) payload.gender = formData.gender;
      if (formData.emergency_contact_name) payload.emergency_contact_name = formData.emergency_contact_name;
      if (formData.emergency_contact_phone) payload.emergency_contact_phone = formData.emergency_contact_phone;
    }
    if (role === "doctor") {
      payload.specialization = formData.specialization;
      payload.license_number = formData.license_number;
    }
    if (role === "medical_center") {
      payload.center_name = formData.name;
      payload.license_number = formData.license_number;
      payload.address = formData.address;
      payload.center_type = formData.center_type;
      payload.regulator = formData.regulator;
      payload.license_expires_at = formData.license_expires_at;
    }

    setLoading(true);
    try {
      const res = await api.post(ROLE_ENDPOINTS[role], payload);
      navigate("/login", {
        state: {
          registered: true,
          verifyEmail: res.data.email_verification_required,
          email: payload.email,
        },
      });
    } catch (err) {
      if (err.response?.status === 409 || err.response?.status === 400) {
        const detail = err.response?.data?.detail;
        setServerError(detail || "An account with this email already exists. Please log in.");
      } else {
        setServerError("Registration failed. Please try again later.");
      }
      // An email that is already taken is on the first step.
      if (isPatient) goTo(0);
    } finally {
      setLoading(false);
    }
  };

  // An unknown role in the address goes back to the role choice.
  if (!ROLE_LABELS[role]) return <Navigate to="/register" replace />;

  const accountFields = (
    <>
      <Field
        label={role === "medical_center" ? "Center name" : "Full name"}
        name="name"
        autoComplete={role === "medical_center" ? "organization" : "name"}
        placeholder={role === "medical_center" ? "City General Hospital" : "Muhammad Ali"}
        value={formData.name}
        onChange={handleChange}
        error={errors.name}
      />
      <Field label="Email" name="email" type="email" autoComplete="email" placeholder="you@example.com" value={formData.email} onChange={handleChange} error={errors.email} />
    </>
  );

  const passwordFields = (
    <>
      <div>
        <Field label="Password" name="password" type="password" autoComplete="new-password" value={formData.password} onChange={handleChange} error={errors.password} />
        <PasswordStrength password={formData.password} />
      </div>
      <Field label="Confirm password" name="confirmPassword" type="password" autoComplete="new-password" value={formData.confirmPassword} onChange={handleChange} error={errors.confirmPassword} />
    </>
  );

  const identityFields = (
    <>
      <div>
        <label htmlFor="f-cnic" className="field-label">CNIC / B-Form / NICOP</label>
        <input
          id="f-cnic"
          name="cnic"
          inputMode="numeric"
          autoComplete="off"
          value={formData.cnic}
          onChange={(e) => {
            setFormData({ ...formData, cnic: formatCnicInput(e.target.value) });
            setErrors({ ...errors, cnic: "" });
          }}
          placeholder={CNIC_PLACEHOLDER}
          aria-invalid={errors.cnic ? "true" : undefined}
          aria-describedby={errors.cnic ? "f-cnic-hint f-cnic-error" : "f-cnic-hint"}
          className="field font-mono"
        />
        <p id="f-cnic-hint" className="field-hint">
          Hospitals and labs use it with your date of birth to send you reports. Stored encrypted.
        </p>
        {errors.cnic && <p id="f-cnic-error" className="field-error">{errors.cnic}</p>}
      </div>

      <div>
        <label htmlFor="f-date_of_birth" className="field-label">Date of birth</label>
        <input
          id="f-date_of_birth"
          type="date"
          name="date_of_birth"
          autoComplete="bday"
          value={formData.date_of_birth}
          onChange={handleChange}
          max={new Date().toISOString().split("T")[0]}
          aria-invalid={errors.date_of_birth ? "true" : undefined}
          aria-describedby={errors.date_of_birth ? "f-date_of_birth-error" : undefined}
          className="field"
        />
        {errors.date_of_birth && <p id="f-date_of_birth-error" className="field-error">{errors.date_of_birth}</p>}
      </div>

      <div>
        <label htmlFor="f-gender" className="field-label">
          Gender <span className="ml-1.5 font-normal text-muted">(optional)</span>
        </label>
        <select id="f-gender" name="gender" value={formData.gender} onChange={handleChange} className="field">
          <option value="">Select gender</option>
          <option value="male">Male</option>
          <option value="female">Female</option>
          <option value="other">Other</option>
        </select>
      </div>
    </>
  );

  const emergencyFields = (
    <>
      <div>
        <label htmlFor="f-blood_group" className="field-label">
          Blood group <span className="ml-1.5 font-normal text-muted">(optional)</span>
        </label>
        <select id="f-blood_group" name="blood_group" value={formData.blood_group} onChange={handleChange} className="field">
          <option value="">Select blood group</option>
          {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((g) => (
            <option key={g} value={g}>{g}</option>
          ))}
        </select>
      </div>

      <fieldset className="card-inset space-y-5 p-4">
        <legend className="px-1 text-sm font-bold text-ink">
          Emergency contact <span className="ml-1.5 font-normal text-muted">(optional)</span>
        </legend>
        <Field
          label="Contact name"
          name="emergency_contact_name"
          autoComplete="off"
          placeholder="e.g. Ahmed Ali"
          value={formData.emergency_contact_name}
          onChange={handleChange}
          error={errors.emergency_contact_name}
        />
        <Field
          label="Contact phone"
          name="emergency_contact_phone"
          type="tel"
          autoComplete="off"
          placeholder="e.g. +92 300 1234567"
          value={formData.emergency_contact_phone}
          onChange={handleChange}
          error={errors.emergency_contact_phone}
        />
      </fieldset>
    </>
  );

  const doctorFields = (
    <>
      <Field label="Specialization" name="specialization" autoComplete="off" placeholder="e.g. Cardiology" value={formData.specialization} onChange={handleChange} error={errors.specialization} />
      <Field label="Medical license number" name="license_number" autoComplete="off" placeholder="PKM-12345" value={formData.license_number} onChange={handleChange} error={errors.license_number} />
    </>
  );

  const centerFields = (
    <>
      <div>
        <label htmlFor="f-center_type" className="field-label">Type</label>
        <select id="f-center_type" name="center_type" value={formData.center_type} onChange={handleChange} className="field" aria-describedby="f-center_type-hint">
          {CENTER_TYPES.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
        <p id="f-center_type-hint" className="field-hint">
          Hospitals and clinics can verify the doctors who work there. Labs upload reports only.
        </p>
      </div>
      <div>
        <label htmlFor="f-regulator" className="field-label">Regulator</label>
        <select
          id="f-regulator"
          name="regulator"
          value={formData.regulator}
          onChange={handleChange}
          aria-invalid={Boolean(errors.regulator)}
          aria-describedby={errors.regulator ? "f-regulator-hint f-regulator-error" : "f-regulator-hint"}
          className="field"
        >
          <option value="">Select the regulator that licensed your center</option>
          {REGULATORS.map((r) => (
            <option key={r.value} value={r.value}>{r.label}</option>
          ))}
        </select>
        <p id="f-regulator-hint" className="field-hint">
          MedLock checks your licence on this regulator's register before approving your center.
        </p>
        {errors.regulator && <p id="f-regulator-error" className="field-error">{errors.regulator}</p>}
      </div>
      <Field label="Licence number" name="license_number" autoComplete="off" placeholder="As shown on your regulator licence" value={formData.license_number} onChange={handleChange} error={errors.license_number} />
      <div>
        <label htmlFor="f-license_expires_at" className="field-label">Licence valid until</label>
        <input
          id="f-license_expires_at"
          type="date"
          name="license_expires_at"
          value={formData.license_expires_at}
          onChange={handleChange}
          min={new Date().toISOString().split("T")[0]}
          aria-invalid={Boolean(errors.license_expires_at)}
          aria-describedby={errors.license_expires_at ? "f-license_expires_at-error" : undefined}
          className="field"
        />
        {errors.license_expires_at && (
          <p id="f-license_expires_at-error" className="field-error">{errors.license_expires_at}</p>
        )}
      </div>
      <Field label="Address" name="address" autoComplete="street-address" placeholder="123 Main St, Karachi" value={formData.address} onChange={handleChange} error={errors.address} />
    </>
  );

  const stepTitles = ["Create your sign in", "Confirm who you are", "In case of emergency"];
  const stepHints = [
    "You will use these to sign in.",
    "Used to match reports sent to you by hospitals and labs.",
    "Optional. Doctors can see this if an emergency is opened for you. You can skip it.",
  ];

  // ── Render ───────────────────────────────────────────
  return (
    <AuthShell>
      <h1 className="h1">Create your account</h1>
      <p className="mt-2 text-base text-muted">
        Registering as <span className="font-bold text-ink">{ROLE_LABELS[role]}</span>
      </p>

      {isPatient && <Stepper steps={PATIENT_STEPS} current={step} />}

      {serverError && <AuthAlert tone="bad">{serverError}</AuthAlert>}

      <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-5">
        {isPatient ? (
          <>
            <div>
              <h2 ref={stepHeadingRef} tabIndex={-1} className="h3 outline-none">
                {stepTitles[step]}
              </h2>
              <p className="mt-1 text-sm text-muted">{stepHints[step]}</p>
            </div>
            {step === 0 && (
              <>
                {accountFields}
                {passwordFields}
              </>
            )}
            {step === 1 && identityFields}
            {step === 2 && emergencyFields}

            <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-between">
              {step > 0 ? (
                <button type="button" onClick={() => goTo(step - 1)} className="btn btn-secondary btn-lg">
                  <ArrowLeft aria-hidden="true" size={18} />
                  Back
                </button>
              ) : (
                <span />
              )}
              {step < lastStep ? (
                <button type="submit" className="btn btn-primary btn-lg">
                  Next
                  <ArrowRight aria-hidden="true" size={18} />
                </button>
              ) : (
                <button type="submit" disabled={loading} className="btn btn-primary btn-lg">
                  {loading ? "Creating account..." : "Create account"}
                </button>
              )}
            </div>
          </>
        ) : (
          <>
            <fieldset className="space-y-5">
              <legend className="h3 mb-4">{role === "medical_center" ? "Center details" : "Your details"}</legend>
              {accountFields}
              {role === "doctor" ? doctorFields : centerFields}
            </fieldset>
            <fieldset className="space-y-5">
              <legend className="h3 mb-4">Password</legend>
              {passwordFields}
            </fieldset>
            <button type="submit" disabled={loading} className="btn btn-primary btn-lg w-full">
              {loading ? "Creating account..." : "Create account"}
            </button>
          </>
        )}
      </form>

      <div className="mt-6 flex flex-col items-center gap-3 text-sm text-muted">
        <p>
          Already have an account?{" "}
          <Link to="/login" className="link">Sign in</Link>
        </p>
        <button type="button" onClick={() => navigate("/register")} className="link inline-flex items-center gap-1.5 no-underline hover:underline">
          <ArrowLeft aria-hidden="true" size={16} />
          Choose a different role
        </button>
      </div>
    </AuthShell>
  );
}

export default RegisterPage;
