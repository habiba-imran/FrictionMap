// These fictional values stay in the UI. Only field/rule enums reach the API.
export const PROFILE_SAMPLE={name:'Avery Example',email:'avery@example.test',phone:'03001234567',country:'Pakistan',dob:'2000-05-17'};
export const APPOINTMENT_SAMPLE={service:'consultation',date:'2027-02-12',slot:'10:00'};
export const FIELD_LABELS:Record<string,string>={name:'Full name',email:'Email address',phone:'Phone number',country:'Country',dob:'Date of birth',service:'Service',date:'Appointment date',slot:'Appointment slot'};
export const MESSAGES:Record<string,string>={required:'Choose or enter a value.',name_format:'Enter at least a first and last name.',email_format:'Use an email address such as avery@example.test.',phone_format:'Use 11 digits beginning with 03.',country_unavailable:'Choose one of the listed countries.',date_format:'Use a valid date in YYYY-MM-DD format.',service_unavailable:'Choose one of the listed services.',date_unavailable:'Choose 12 February 2027.',slot_unavailable:'Choose an available appointment slot.'};
export function validateProfile(values:Record<string,string>){
  const errors:Record<string,string>={};
  for(const key of Object.keys(PROFILE_SAMPLE))if(!values[key]?.trim())errors[key]='required';
  if(values.name?.trim()&&!/^\S+\s+\S+/.test(values.name.trim()))errors.name='name_format';
  if(values.email?.trim()&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email))errors.email='email_format';
  if(values.phone?.trim()&&!/^03\d{9}$/.test(values.phone))errors.phone='phone_format';
  if(values.country&&!['Pakistan','Nepal','Argentina'].includes(values.country))errors.country='country_unavailable';
  if(values.dob){const date=new Date(values.dob);if(!/^\d{4}-\d{2}-\d{2}$/.test(values.dob)||!Number.isFinite(date.getTime())||date.toISOString().slice(0,10)!==values.dob)errors.dob='date_format';}
  return errors;
}
export function validateAppointment(values:Record<string,string>,step:number){
  const errors:Record<string,string>={};
  if(step===1||step===3){if(!values.service)errors.service='required';else if(!['consultation','follow-up'].includes(values.service))errors.service='service_unavailable';}
  if(step===2||step===3){
    if(!values.date)errors.date='required';else if(values.date!==APPOINTMENT_SAMPLE.date)errors.date='date_unavailable';
    if(!values.slot)errors.slot='required';else if(!['10:00','11:00'].includes(values.slot))errors.slot='slot_unavailable';
  }
  return errors;
}
