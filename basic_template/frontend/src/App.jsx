import React from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import CoverPage from '@pages/LoginPage'
import MainPage from '@pages/MainPage'
import AdminPage from '@pages/AdminPage'
import NotFoundPage from '@pages/NotFoundPage'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<CoverPage />} />
        <Route path="/main" element={<MainPage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
