// SPDX-License-Identifier: MIT
// CPython adapter for the three mapped planes of a Qwen4 PLE table.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <string.h>

enum { PARTS = 128, PLANES = 3 };
static const Py_ssize_t widths[] = {128, 8, 8};
static const char tag[] = "eye_gather.v1";

typedef struct {
    Py_ssize_t rows;
    Py_buffer views[PARTS][PLANES];
    const char *base[PARTS][PLANES];
} Table;

static void release_table(Table *t) {
    for (int i = 0; i < PARTS; ++i)
        for (int j = 0; j < PLANES; ++j)
            if (t->views[i][j].obj) PyBuffer_Release(&t->views[i][j]);
    PyMem_Free(t);
}

static void destroy(PyObject *capsule) {
    Table *t = PyCapsule_GetPointer(capsule, tag);
    if (t) release_table(t);
}

static PyObject *bind_table(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *parts;
    Py_ssize_t rows;
    if (!PyArg_ParseTuple(args, "O!n", &PyList_Type, &parts, &rows)) return NULL;
    if (PyList_Size(parts) != PARTS || rows <= 0 || rows > PY_SSIZE_T_MAX / 128)
        return PyErr_Format(PyExc_ValueError, "invalid shard count or row capacity");
    Table *t = PyMem_Calloc(1, sizeof(Table));
    if (!t) return PyErr_NoMemory();
    t->rows = rows;
    for (int i = 0; i < PARTS; ++i) {
        PyObject *fields = PyList_GetItem(parts, i);
        if (!fields) goto fail;
        if (!PyList_Check(fields) || PyList_Size(fields) != PLANES) goto layout;
        for (int j = 0; j < PLANES; ++j) {
            PyObject *spec = PyList_GetItem(fields, j), *owner;
            Py_ssize_t start, width;
            if (!spec) goto fail;
            if (!PyTuple_Check(spec) || PyTuple_Size(spec) != 3 ||
                !PyLong_CheckExact(PyTuple_GetItem(spec, 1)) ||
                !PyLong_CheckExact(PyTuple_GetItem(spec, 2))) goto layout;
            if (!PyArg_ParseTuple(spec, "Onn", &owner, &start, &width)) goto fail;
            if (width != widths[j] || start < 0) goto layout;
            Py_buffer *v = &t->views[i][j];
            if (PyObject_GetBuffer(owner, v, PyBUF_SIMPLE) != 0) goto fail;
            if (!v->readonly || !v->buf || start > v->len || v->len - start < rows * width)
                goto layout;
            t->base[i][j] = (const char *)v->buf + start;
        }
    }
    PyObject *handle = PyCapsule_New(t, tag, destroy);
    if (handle) return handle;
    goto fail;
layout:
    PyErr_SetString(PyExc_ValueError, "expected three complete read-only planes per shard");
fail:
    release_table(t);
    return NULL;
}

static PyObject *gather(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *handle, *indices;
    if (!PyArg_ParseTuple(args, "OO!", &handle, &PyList_Type, &indices)) return NULL;
    Table *t = PyCapsule_GetPointer(handle, tag);
    if (!t) return NULL;
    Py_ssize_t n = PyList_Size(indices);
    if (n > PY_SSIZE_T_MAX / 128) return PyErr_NoMemory();
    PyObject *result = PyList_New(PLANES);
    if (!result) return NULL;
    char *out[PLANES];
    for (int j = 0; j < PLANES; ++j) {
        PyObject *buf = PyByteArray_FromStringAndSize(NULL, n * widths[j]);
        if (!buf) goto fail;
        out[j] = PyByteArray_AS_STRING(buf);
        PyList_SET_ITEM(result, j, buf);
    }
    // Keep the GIL while borrowing list elements. All source spans were checked at bind.
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = PyList_GET_ITEM(indices, i);
        if (!PyLong_CheckExact(item)) {
            PyErr_SetString(PyExc_TypeError, "expected integer row");
            goto fail;
        }
        Py_ssize_t id = PyLong_AsSsize_t(item);
        if (id < 0 || id >= PARTS * t->rows) {
            if (!PyErr_Occurred()) PyErr_SetString(PyExc_ValueError, "row outside table");
            goto fail;
        }
        Py_ssize_t shard = id / t->rows, row = id % t->rows;
        const char **src = t->base[shard];
        memcpy(out[0] + i * 128, src[0] + row * 128, 128);
        memcpy(out[1] + i * 8, src[1] + row * 8, 8);
        memcpy(out[2] + i * 8, src[2] + row * 8, 8);
    }
    return result;
fail:
    Py_DECREF(result);
    return NULL;
}

// Opt-in parallel gather for large sparse prefills. Never pass a borrowed
// Python list to workers. Each owns a disjoint output slice and can fault
// a different page while the other threads wait on file-backed mappings.
enum { MAX_READERS = 8 };
typedef struct {
    const Table *table;
    const Py_ssize_t *ids;
    Py_ssize_t start,stop;
    char *out[PLANES];
    atomic_int finished;
} Chunk;

static void *pack_chunk(void *arg) {
    Chunk *c=arg;
    const Table *t=c->table;
    for (Py_ssize_t i=c->start;i<c->stop;i++) {
        Py_ssize_t id=c->ids[i],shard=id/t->rows,row=id%t->rows;
        memcpy(c->out[0]+128*i,t->base[shard][0]+128*row,128);
        memcpy(c->out[1]+8*i,t->base[shard][1]+8*row,8);
        memcpy(c->out[2]+8*i,t->base[shard][2]+8*row,8);
    }
    atomic_store_explicit(&c->finished,1,memory_order_release);
    return NULL;
}

static PyObject *parallel(PyObject *self,PyObject *args) {
    (void)self;
    PyObject *handle,*indices,*width,*result=NULL;
    if (!PyArg_ParseTuple(args,"OO!O",&handle,&PyList_Type,&indices,&width)) return NULL;
    Table *t=PyCapsule_GetPointer(handle,tag);
    if (!t) return NULL;
    if (!PyLong_CheckExact(width)) return PyErr_Format(PyExc_TypeError,"reader count");
    Py_ssize_t readers=PyLong_AsSsize_t(width), n=PyList_Size(indices);
    if (PyErr_Occurred()) return NULL;
    if (readers<1 || readers>MAX_READERS) return PyErr_Format(PyExc_ValueError,"use 1 to 8 readers");
    if (n>PY_SSIZE_T_MAX/128) return PyErr_NoMemory();
    Py_ssize_t *ids=PyMem_Malloc((size_t)(n?n:1)*sizeof *ids);
    if (!ids) return PyErr_NoMemory();
    for (Py_ssize_t i=0;i<n;++i) {
        PyObject *item=PyList_GET_ITEM(indices,i);
        if (!PyLong_CheckExact(item)) {
            PyErr_SetString(PyExc_TypeError,"expected integer row");
            goto fail;
        }
        ids[i]=PyLong_AsSsize_t(item);
        if (ids[i]<0 || ids[i]>=PARTS*t->rows) {
            if (!PyErr_Occurred()) PyErr_SetString(PyExc_ValueError,"row outside table");
            goto fail;
        }
    }
    result=PyList_New(PLANES);
    if (!result) goto fail;
    Chunk chunks[MAX_READERS];
    pthread_t threads[MAX_READERS-1];
    if (n<readers) readers=n;
    for (int j=0;j<PLANES;++j) {
        PyObject *buf=PyByteArray_FromStringAndSize(NULL,n*widths[j]);
        if (!buf) goto fail;
        PyList_SET_ITEM(result,j,buf);
        for (int i=0;i<readers;++i) chunks[i].out[j]=PyByteArray_AS_STRING(buf);
    }
    int started=0,join_failed=0;
    for (int i=0;i<readers;++i) {
        chunks[i].ids=ids;
        chunks[i].table=t;
        chunks[i].start=n*i/readers;
        chunks[i].stop=n*(i+1)/readers;
        atomic_init(&chunks[i].finished,0);
    }
    // Keep the handle, exported buffers and result alive until every join.
    // Workers use only native pointers. No Python callbacks or detached work.
    for (int i=1;i<readers;++i) {
        if (pthread_create(threads+started,NULL,pack_chunk,chunks+i)) break;
        started++;
    }
    if (readers) pack_chunk(&chunks[0]);
    for (int i=0;i<started;++i) {
        if (pthread_join(threads[i],NULL)) {
            // Even a failed join must not release a worker's source or destination.
            while (!atomic_load_explicit(&chunks[i+1].finished,memory_order_acquire))
                sched_yield();
            join_failed=1;
        }
    }
    if (join_failed || (readers && started+1!=readers)) {
        PyErr_SetString(PyExc_RuntimeError,"could not create or join all readers");
        goto fail;
    }
    PyMem_Free(ids);
    return result;
fail:
    PyMem_Free(ids);
    Py_XDECREF(result);
    return NULL;
}

static PyMethodDef methods[] = {
    {"bind", bind_table, METH_VARARGS, "Hold verified buffer views until handle destruction."},
    {"gather", gather, METH_VARARGS, "Pack rows in request order, with duplicates."},
    {"parallel", parallel, METH_VARARGS, "Pack rows using one to eight readers, then join."},
    {NULL, NULL, 0, NULL}
};
static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT, .m_name="eye_gather", .m_size=-1, .m_methods=methods
};
PyMODINIT_FUNC PyInit_eye_gather(void) { return PyModule_Create(&module); }
