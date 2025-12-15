import { useState, useEffect } from 'react'
import './App.css'

const API_BASE_URL = 'http://localhost:5000/api'

function App() {
  const [currentPage, setCurrentPage] = useState('tickets') // 'tickets' or 'reports'
  const [tickets, setTickets] = useState([])
  const [events, setEvents] = useState([])
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [showForm, setShowForm] = useState(false)
  const [editingTicket, setEditingTicket] = useState(null)
  const [formData, setFormData] = useState({
    event_id: '',
    seller_id: '',
    price: '',
    status: 'available'
  })
  const [newEvent, setNewEvent] = useState({ name: '', date: '', sport: '' })
  const [newUser, setNewUser] = useState({ name: '', email: '' })
  const [showNewEventForm, setShowNewEventForm] = useState(false)
  const [showNewUserForm, setShowNewUserForm] = useState(false)

  // Fetch all data
  useEffect(() => {
    fetchAllData()
  }, [])

  const fetchAllData = async () => {
    setLoading(true)
    setError(null)
    try {
      const [ticketsRes, eventsRes, usersRes] = await Promise.all([
        fetch(`${API_BASE_URL}/tickets`),
        fetch(`${API_BASE_URL}/events`),
        fetch(`${API_BASE_URL}/users`)
      ])

      if (!ticketsRes.ok || !eventsRes.ok || !usersRes.ok) {
        throw new Error('Failed to fetch data')
      }

      const [ticketsData, eventsData, usersData] = await Promise.all([
        ticketsRes.json(),
        eventsRes.json(),
        usersRes.json()
      ])

      setTickets(ticketsData)
      setEvents(eventsData)
      setUsers(usersData)
    } catch (err) {
      setError(err.message)
      console.error('Error fetching data:', err)
    } finally {
      setLoading(false)
    }
  }

  const handleCreateEvent = async (e) => {
    e.preventDefault()
    try {
      const response = await fetch(`${API_BASE_URL}/events`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newEvent)
      })

      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.error || 'Failed to create event')
      }

      const createdEvent = await response.json()
      // Refresh events list from database to ensure we have the latest data
      const eventsRes = await fetch(`${API_BASE_URL}/events`)
      if (eventsRes.ok) {
        const eventsData = await eventsRes.json()
        setEvents(eventsData)
      } else {
        console.warn('Failed to refresh events list after creation')
      }
      // Set the newly created event as selected
      setFormData({ ...formData, event_id: createdEvent.event_id })
      setNewEvent({ name: '', date: '', sport: '' })
      setShowNewEventForm(false)
      // Show success message
      alert(`Event "${createdEvent.name}" created successfully!`)
    } catch (err) {
      console.error('Error creating event:', err)
      alert(`Error creating event: ${err.message}`)
    }
  }

  const handleCreateUser = async (e) => {
    e.preventDefault()
    try {
      const response = await fetch(`${API_BASE_URL}/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newUser)
      })

      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.error || 'Failed to create user')
      }

      const createdUser = await response.json()
      // Refresh users list from database to ensure we have the latest data
      const usersRes = await fetch(`${API_BASE_URL}/users`)
      if (usersRes.ok) {
        const usersData = await usersRes.json()
        setUsers(usersData)
      } else {
        console.warn('Failed to refresh users list after creation')
      }
      // Set the newly created user as selected
      setFormData({ ...formData, seller_id: createdUser.user_id })
      setNewUser({ name: '', email: '' })
      setShowNewUserForm(false)
      // Show success message
      alert(`User "${createdUser.name}" created successfully!`)
    } catch (err) {
      console.error('Error creating user:', err)
      alert(`Error creating user: ${err.message}`)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError(null)

    try {
      const ticketData = {
        event_id: parseInt(formData.event_id),
        seller_id: parseInt(formData.seller_id),
        price: parseFloat(formData.price),
        status: formData.status
      }

      const url = editingTicket
        ? `${API_BASE_URL}/tickets/${editingTicket.ticket_id}`
        : `${API_BASE_URL}/tickets`
      const method = editingTicket ? 'PUT' : 'POST'

      const response = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(ticketData)
      })

      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.error || 'Failed to save ticket')
      }

      await fetchAllData()
      handleCancel()
    } catch (err) {
      setError(err.message)
      alert(`Error: ${err.message}`)
    }
  }

  const handleEdit = (ticket) => {
    setEditingTicket(ticket)
    setFormData({
      event_id: ticket.event_id,
      seller_id: ticket.seller_id,
      price: ticket.price,
      status: ticket.status
    })
    setShowForm(true)
  }

  const handleDelete = async (ticketId) => {
    if (!confirm('Are you sure you want to delete this ticket?')) {
      return
    }

    try {
      const response = await fetch(`${API_BASE_URL}/tickets/${ticketId}`, {
        method: 'DELETE'
      })

      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.error || 'Failed to delete ticket')
      }

      await fetchAllData()
    } catch (err) {
      alert(`Error: ${err.message}`)
    }
  }

  const handleCancel = () => {
    setShowForm(false)
    setEditingTicket(null)
    setFormData({ event_id: '', seller_id: '', price: '', status: 'available' })
    setShowNewEventForm(false)
    setShowNewUserForm(false)
  }

  const getStatusColor = (status) => {
    switch (status) {
      case 'available': return '#4caf50'
      case 'sold': return '#2196f3'
      case 'cancelled': return '#f44336'
      default: return '#757575'
    }
  }

  // Reports page state
  const [reportFilters, setReportFilters] = useState({
    event_id: '',
    seller_id: '',
    status: '',
    start_date: '',
    end_date: '',
    min_price: '',
    max_price: ''
  })
  const [reportData, setReportData] = useState(null)
  const [reportLoading, setReportLoading] = useState(false)

  const handleGenerateReport = async () => {
    setReportLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (reportFilters.event_id) params.append('event_id', reportFilters.event_id)
      if (reportFilters.seller_id) params.append('seller_id', reportFilters.seller_id)
      if (reportFilters.status) params.append('status', reportFilters.status)
      if (reportFilters.start_date) params.append('start_date', reportFilters.start_date)
      if (reportFilters.end_date) params.append('end_date', reportFilters.end_date)
      if (reportFilters.min_price) params.append('min_price', reportFilters.min_price)
      if (reportFilters.max_price) params.append('max_price', reportFilters.max_price)

      const response = await fetch(`${API_BASE_URL}/reports/tickets?${params.toString()}`)
      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.error || 'Failed to generate report')
      }

      const data = await response.json()
      setReportData(data)
    } catch (err) {
      setError(err.message)
      alert(`Error generating report: ${err.message}`)
    } finally {
      setReportLoading(false)
    }
  }

  if (loading) {
    return <div className="container">Loading...</div>
  }

  return (
    <div className="container">
      <h1>Ticket Management System</h1>
      
      {/* Navigation Tabs */}
      <div className="nav-tabs">
        <button 
          className={`nav-tab ${currentPage === 'tickets' ? 'active' : ''}`}
          onClick={() => setCurrentPage('tickets')}
        >
          Tickets
        </button>
        <button 
          className={`nav-tab ${currentPage === 'reports' ? 'active' : ''}`}
          onClick={() => setCurrentPage('reports')}
        >
          Reports
        </button>
      </div>
      
      {error && <div className="error">Error: {error}</div>}

      {currentPage === 'reports' ? (
        <ReportsPage 
          events={events}
          users={users}
          reportFilters={reportFilters}
          setReportFilters={setReportFilters}
          reportData={reportData}
          reportLoading={reportLoading}
          handleGenerateReport={handleGenerateReport}
        />
      ) : (
        <>
          {!showForm ? (
            <>
              <button className="btn btn-primary" onClick={() => setShowForm(true)}>
                Add New Ticket
              </button>

              <table className="tickets-table">
            <thead>
              <tr>
                <th>Ticket ID</th>
                <th>Event</th>
                <th>Event Date</th>
                <th>Sport</th>
                <th>Seller</th>
                <th>Price</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {tickets.length === 0 ? (
                <tr>
                  <td colSpan="8" style={{ textAlign: 'center' }}>
                    No tickets found. Create your first ticket!
                  </td>
                </tr>
              ) : (
                tickets.map((ticket) => (
                  <tr key={ticket.ticket_id}>
                    <td>{ticket.ticket_id}</td>
                    <td>{ticket.event_name || 'N/A'}</td>
                    <td>{ticket.event_date ? new Date(ticket.event_date).toLocaleDateString() : 'N/A'}</td>
                    <td>{ticket.sport || 'N/A'}</td>
                    <td>{ticket.seller_name || 'N/A'}</td>
                    <td>${parseFloat(ticket.price).toFixed(2)}</td>
                    <td>
                      <span 
                        className="status-badge" 
                        style={{ backgroundColor: getStatusColor(ticket.status) }}
                      >
                        {ticket.status}
                      </span>
                    </td>
                    <td>
                      <button 
                        className="btn btn-edit" 
                        onClick={() => handleEdit(ticket)}
                      >
                        Edit
                      </button>
                      <button 
                        className="btn btn-delete" 
                        onClick={() => handleDelete(ticket.ticket_id)}
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
            </>
          ) : (
            <div className="form-container">
          <h2>{editingTicket ? 'Edit Ticket' : 'Create New Ticket'}</h2>
          
          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label>Event *</label>
              <div className="select-with-button">
                <select
                  value={formData.event_id}
                  onChange={(e) => setFormData({ ...formData, event_id: e.target.value })}
                  required
                >
                  <option value="">Select an event</option>
                  {events.map((event) => (
                    <option key={event.event_id} value={event.event_id}>
                      {event.name} - {event.date ? new Date(event.date).toLocaleDateString() : ''} ({event.sport || 'N/A'})
                    </option>
                  ))}
                </select>
                <button 
                  type="button" 
                  className="btn btn-secondary"
                  onClick={() => setShowNewEventForm(!showNewEventForm)}
                >
                  {showNewEventForm ? 'Cancel' : '+ New Event'}
                </button>
              </div>
              
              {showNewEventForm && (
                <div className="nested-form">
                  <h3>Create New Event</h3>
                  <input
                    type="text"
                    placeholder="Event Name"
                    value={newEvent.name}
                    onChange={(e) => setNewEvent({ ...newEvent, name: e.target.value })}
                    required
                  />
                  <input
                    type="date"
                    placeholder="Date"
                    value={newEvent.date}
                    onChange={(e) => setNewEvent({ ...newEvent, date: e.target.value })}
                    required
                  />
                  <input
                    type="text"
                    placeholder="Sport"
                    value={newEvent.sport}
                    onChange={(e) => setNewEvent({ ...newEvent, sport: e.target.value })}
                  />
                  <button type="button" className="btn btn-primary" onClick={handleCreateEvent}>
                    Create Event
                  </button>
                </div>
              )}
            </div>

            <div className="form-group">
              <label>Seller (User) *</label>
              <div className="select-with-button">
                <select
                  value={formData.seller_id}
                  onChange={(e) => setFormData({ ...formData, seller_id: e.target.value })}
                  required
                >
                  <option value="">Select a seller</option>
                  {users.map((user) => (
                    <option key={user.user_id} value={user.user_id}>
                      {user.name} ({user.email})
                    </option>
                  ))}
                </select>
                <button 
                  type="button" 
                  className="btn btn-secondary"
                  onClick={() => setShowNewUserForm(!showNewUserForm)}
                >
                  {showNewUserForm ? 'Cancel' : '+ New User'}
                </button>
              </div>
              
              {showNewUserForm && (
                <div className="nested-form">
                  <h3>Create New User</h3>
                  <input
                    type="text"
                    placeholder="Name"
                    value={newUser.name}
                    onChange={(e) => setNewUser({ ...newUser, name: e.target.value })}
                    required
                  />
                  <input
                    type="email"
                    placeholder="Email"
                    value={newUser.email}
                    onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                    required
                  />
                  <button type="button" className="btn btn-primary" onClick={handleCreateUser}>
                    Create User
                  </button>
                </div>
              )}
            </div>

            <div className="form-group">
              <label>Price *</label>
              <input
                type="number"
                step="0.01"
                min="0"
                value={formData.price}
                onChange={(e) => setFormData({ ...formData, price: e.target.value })}
                required
              />
            </div>

            <div className="form-group">
              <label>Status *</label>
              <select
                value={formData.status}
                onChange={(e) => setFormData({ ...formData, status: e.target.value })}
                required
              >
                <option value="available">Available</option>
                <option value="sold">Sold</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>

            <div className="form-actions">
              <button type="submit" className="btn btn-primary">
                {editingTicket ? 'Update Ticket' : 'Create Ticket'}
              </button>
              <button type="button" className="btn btn-secondary" onClick={handleCancel}>
                Cancel
              </button>
            </div>
          </form>
            </div>
          )}
        </>
      )}
    </div>
  )
}

// Reports Page Component
function ReportsPage({ 
  events, 
  users, 
  reportFilters, 
  setReportFilters, 
  reportData, 
  reportLoading, 
  handleGenerateReport 
}) {
  const getStatusColor = (status) => {
    switch (status) {
      case 'available': return '#4caf50'
      case 'sold': return '#2196f3'
      case 'cancelled': return '#f44336'
      default: return '#757575'
    }
  }

  return (
    <div className="reports-container">
      <h2>Ticket Reports</h2>
      
      <div className="report-filters">
        <h3>Filter Options</h3>
        <div className="filters-grid">
          <div className="form-group">
            <label>Event</label>
            <select
              value={reportFilters.event_id}
              onChange={(e) => setReportFilters({ ...reportFilters, event_id: e.target.value })}
            >
              <option value="">All Events</option>
              {events.map((event) => (
                <option key={event.event_id} value={event.event_id}>
                  {event.name} - {event.date ? new Date(event.date).toLocaleDateString() : ''}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label>Seller</label>
            <select
              value={reportFilters.seller_id}
              onChange={(e) => setReportFilters({ ...reportFilters, seller_id: e.target.value })}
            >
              <option value="">All Sellers</option>
              {users.map((user) => (
                <option key={user.user_id} value={user.user_id}>
                  {user.name} ({user.email})
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label>Status</label>
            <select
              value={reportFilters.status}
              onChange={(e) => setReportFilters({ ...reportFilters, status: e.target.value })}
            >
              <option value="">All Statuses</option>
              <option value="available">Available</option>
              <option value="sold">Sold</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </div>

          <div className="form-group">
            <label>Start Date</label>
            <input
              type="date"
              value={reportFilters.start_date}
              onChange={(e) => setReportFilters({ ...reportFilters, start_date: e.target.value })}
            />
          </div>

          <div className="form-group">
            <label>End Date</label>
            <input
              type="date"
              value={reportFilters.end_date}
              onChange={(e) => setReportFilters({ ...reportFilters, end_date: e.target.value })}
            />
          </div>

          <div className="form-group">
            <label>Min Price</label>
            <input
              type="number"
              step="0.01"
              min="0"
              value={reportFilters.min_price}
              onChange={(e) => setReportFilters({ ...reportFilters, min_price: e.target.value })}
            />
          </div>

          <div className="form-group">
            <label>Max Price</label>
            <input
              type="number"
              step="0.01"
              min="0"
              value={reportFilters.max_price}
              onChange={(e) => setReportFilters({ ...reportFilters, max_price: e.target.value })}
            />
          </div>
        </div>

        <button 
          className="btn btn-primary" 
          onClick={handleGenerateReport}
          disabled={reportLoading}
        >
          {reportLoading ? 'Generating Report...' : 'Generate Report'}
        </button>
      </div>

      {reportData && (
        <div className="report-results">
          <h3>Report Results</h3>
          
          {/* Statistics */}
          <div className="statistics-grid">
            <div className="stat-card">
              <h4>Total Tickets</h4>
              <p className="stat-value">{reportData.statistics.total_tickets}</p>
            </div>
            <div className="stat-card">
              <h4>Total Revenue</h4>
              <p className="stat-value">${reportData.statistics.total_revenue.toFixed(2)}</p>
            </div>
            <div className="stat-card">
              <h4>Average Price</h4>
              <p className="stat-value">${reportData.statistics.average_price.toFixed(2)}</p>
            </div>
          </div>

          {/* Status Breakdown */}
          <div className="report-section">
            <h4>Status Breakdown</h4>
            <div className="status-breakdown">
              {Object.entries(reportData.statistics.status_breakdown).map(([status, count]) => (
                <div key={status} className="status-item">
                  <span 
                    className="status-badge" 
                    style={{ backgroundColor: getStatusColor(status) }}
                  >
                    {status}
                  </span>
                  <span className="status-count">{count} tickets</span>
                </div>
              ))}
            </div>
          </div>

          {/* Tickets by Event */}
          {Object.keys(reportData.statistics.tickets_by_event).length > 0 && (
            <div className="report-section">
              <h4>Tickets by Event</h4>
              <ul className="breakdown-list">
                {Object.entries(reportData.statistics.tickets_by_event).map(([event, count]) => (
                  <li key={event}>
                    <strong>{event}:</strong> {count} tickets
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Tickets by Seller */}
          {Object.keys(reportData.statistics.tickets_by_seller).length > 0 && (
            <div className="report-section">
              <h4>Tickets by Seller</h4>
              <ul className="breakdown-list">
                {Object.entries(reportData.statistics.tickets_by_seller).map(([seller, count]) => (
                  <li key={seller}>
                    <strong>{seller}:</strong> {count} tickets
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Ticket Details Table */}
          <div className="report-section">
            <h4>Ticket Details</h4>
            <table className="tickets-table">
              <thead>
                <tr>
                  <th>Ticket ID</th>
                  <th>Event</th>
                  <th>Event Date</th>
                  <th>Sport</th>
                  <th>Seller</th>
                  <th>Price</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {reportData.tickets.length === 0 ? (
                  <tr>
                    <td colSpan="7" style={{ textAlign: 'center' }}>
                      No tickets found matching the filters.
                    </td>
                  </tr>
                ) : (
                  reportData.tickets.map((ticket) => (
                    <tr key={ticket.ticket_id}>
                      <td>{ticket.ticket_id}</td>
                      <td>{ticket.event_name || 'N/A'}</td>
                      <td>{ticket.event_date ? new Date(ticket.event_date).toLocaleDateString() : 'N/A'}</td>
                      <td>{ticket.sport || 'N/A'}</td>
                      <td>{ticket.seller_name || 'N/A'}</td>
                      <td>${parseFloat(ticket.price).toFixed(2)}</td>
                      <td>
                        <span 
                          className="status-badge" 
                          style={{ backgroundColor: getStatusColor(ticket.status) }}
                        >
                          {ticket.status}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

export default App
