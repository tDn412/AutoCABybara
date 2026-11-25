// problem+json bodies of the API: 422 errors[].loc mapped to form fields, text for people.
import { describe, expect, it } from 'vitest'

import { ApiError, fieldErrors, isProblem, problemText } from '@/api/problem'

const p422 = {
  type: 'urn:aiops:problem:validation',
  title: 'Dữ liệu không hợp lệ',
  status: 422,
  errors: [
    { loc: ['body', 'title'], msg: 'Tiêu đề tối đa 200 ký tự' },
    { loc: ['body', 'body'], msg: 'Nội dung tối đa 5000 ký tự' },
    { loc: ['body', 'title'], msg: 'second message for the same field is dropped' },
    { loc: ['query', 'limit'], msg: 'limit tối đa 200' },
    { loc: ['body', 'tags', 0], msg: 'tag rỗng' },
    { loc: [], msg: 'Thiếu body' },
  ],
}

describe('fieldErrors', () => {
  it('maps FastAPI locations to the known fields, the rest goes to other', () => {
    const out = fieldErrors(p422, ['title', 'body'])
    expect(out.fields).toEqual({ title: 'Tiêu đề tối đa 200 ký tự', body: 'Nội dung tối đa 5000 ký tự' })
    expect(out.other).toEqual(['limit tối đa 200', 'tag rỗng', 'Thiếu body'])
  })

  it('maps Django style locations without the "body" prefix', () => {
    const out = fieldErrors({ ...p422, errors: [{ loc: ['title'], msg: 'Bắt buộc' }] }, ['title'])
    expect(out).toEqual({ fields: { title: 'Bắt buộc' }, other: [] })
  })

  it('a one-element loc is a field name, a nested loc uses its first segment', () => {
    const errors = [
      { loc: ['body'], msg: 'Nội dung quá dài' },
      { loc: ['body', 'title', 'x'], msg: 'nested' },
      { loc: ['path', 'note_id'], msg: 'sai mã' },
    ]
    expect(fieldErrors({ type: 'x', title: 'y', status: 422, errors }, ['title', 'body'])).toEqual({
      fields: { body: 'Nội dung quá dài', title: 'nested' },
      other: ['sai mã'],
    })
  })

  it('a problem without errors gives nothing', () => {
    expect(fieldErrors({ type: 'x', title: 'y', status: 403 }, ['title'])).toEqual({ fields: {}, other: [] })
    expect(fieldErrors({ type: 'x', title: 'y', status: 422, errors: null }, ['title'])).toEqual({ fields: {}, other: [] })
    expect(fieldErrors(undefined, ['title'])).toEqual({ fields: {}, other: [] })
  })

  it('ignores malformed entries', () => {
    const bad = { type: 'x', title: 'y', status: 422, errors: [null, { loc: 'title', msg: 1 }, { msg: 'm' }] }
    expect(fieldErrors(bad as never, ['title'])).toEqual({ fields: {}, other: ['m'] })
  })
})

describe('isProblem', () => {
  it.each([
    [{ type: 'urn:aiops:problem:not-found', title: 'Không tìm thấy', status: 404 }, true],
    [{ title: 'x', status: 404 }, false],
    [{ type: 'x', title: 'y', status: '404' }, false],
    ['Internal Server Error', false],
    [null, false],
  ])('%j -> %s', (value, expected) => {
    expect(isProblem(value)).toBe(expected)
  })
})

describe('problemText', () => {
  it('names the source of a 503 source-unavailable in Vietnamese', () => {
    const body = { type: 'urn:aiops:problem:source-unavailable', title: 'Nguồn dữ liệu không trả lời', status: 503, detail: 'database is not reachable', source: 'postgres' }
    expect(problemText(new ApiError(503, body))).toBe('Cơ sở dữ liệu không trả lời, thử lại sau')
    expect(problemText(new ApiError(503, { ...body, source: 'openfga' }))).toBe('Phân quyền (openfga) không trả lời, thử lại sau')
  })


  it('prefers detail, then title', () => {
    expect(problemText(new ApiError(404, { type: 'x', title: 'Không tìm thấy', status: 404, detail: 'Ghi chú n1 không có' }))).toBe('Ghi chú n1 không có')
    expect(problemText(new ApiError(403, { type: 'x', title: 'Không có quyền', status: 403 }))).toBe('Không có quyền')
  })

  it('falls back to the status when the body is not a problem', () => {
    expect(problemText(new ApiError(502, undefined))).toBe('Máy chủ trả lỗi HTTP 502')
  })

  it('a network error has its own text', () => {
    expect(problemText(new TypeError('Failed to fetch'))).toBe('Không kết nối được máy chủ')
  })
})

describe('ApiError', () => {
  it('keeps the slug of the problem type', () => {
    const e = new ApiError(404, { type: 'urn:aiops:problem:not-found', title: 'Không tìm thấy', status: 404 })
    expect(e.slug).toBe('not-found')
    expect(new ApiError(500, undefined).slug).toBeNull()
  })
})
