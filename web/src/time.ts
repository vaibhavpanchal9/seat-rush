// All times are times in India, wherever the visitor is.

const inIndia = (parts: Intl.DateTimeFormatOptions) => {
  const format = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', ...parts })
  return (moment: string) => format.format(new Date(moment)).replace(',', '')
}

export const shortDay = inIndia({ weekday: 'short', day: 'numeric' }) // Wed 30
export const longDay = inIndia({ weekday: 'long', day: 'numeric', month: 'long' })
export const day = inIndia({ day: 'numeric', month: 'long', year: 'numeric' }) // 31 December 2026
export const time = inIndia({ hour: 'numeric', minute: '2-digit', hour12: true }) // 7:30 pm
