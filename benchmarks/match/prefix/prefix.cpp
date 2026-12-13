// Same synthetic prefix experiment on Apple Metal and Vulkan. No prompt or text I/O.
#include <llama.h>
#include <ggml-backend.h>
#ifdef __APPLE__
#include <CommonCrypto/CommonDigest.h>
#else
#include <openssl/evp.h>
#endif
#include <algorithm>
#include <array>
#include <atomic>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <time.h>
#include <vector>

// The b10280 shared llama-common library exports these, including on Homebrew,
// which omits common/build-info.h from its installed headers.
int llama_build_number();
const char * llama_commit();

namespace {
using namespace std;
constexpr int shared = 1050, unique_n = 29, prompt = shared + unique_n;
constexpr int questions = 4, generated = 5, vocab_size = 128256;
constexpr uint32_t seed = 0x45594531;
constexpr auto fixture_sha = "6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6";
constexpr auto input_sha = "4a8524276e11731ec6fff49f7b6f3fd12c8579727ae969ddca6e932567574ae0";
using Prompts = array<llama_token, questions * prompt>;
using Answers = array<llama_token, questions * generated>;
#ifdef __APPLE__
constexpr auto backend = "Metal";
#else
constexpr auto backend = "Vulkan";
#endif

void require(bool ok, const char * reason) {
    if (!ok) throw runtime_error(reason);
}

int64_t now_ns() {
    timespec ts{};
    require(clock_gettime(CLOCK_MONOTONIC, &ts) == 0, "clock error");
    return int64_t(ts.tv_sec) * 1000000000 + ts.tv_nsec;
}

class Sha256 {
#ifdef __APPLE__
    CC_SHA256_CTX ctx;
#else
    unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> ctx{EVP_MD_CTX_new(), EVP_MD_CTX_free};
#endif
public:
    Sha256() {
#ifdef __APPLE__
        require(CC_SHA256_Init(&ctx) == 1, "hash init");
#else
        require(ctx && EVP_DigestInit_ex(ctx.get(), EVP_sha256(), nullptr) == 1, "hash init");
#endif
    }
    void add(const void * data, size_t size) {
#ifdef __APPLE__
        require(CC_SHA256_Update(&ctx, data, CC_LONG(size)) == 1, "hash update");
#else
        require(EVP_DigestUpdate(ctx.get(), data, size) == 1, "hash update");
#endif
    }
    string finish() {
        unsigned char bytes[32];
#ifdef __APPLE__
        require(CC_SHA256_Final(bytes, &ctx) == 1, "hash final");
#else
        require(EVP_DigestFinal_ex(ctx.get(), bytes, nullptr) == 1, "hash final");
#endif
        string hex;
        for (auto b : bytes) {
            hex += "0123456789abcdef"[b >> 4];
            hex += "0123456789abcdef"[b & 15];
        }
        return hex;
    }
};

void check_fixture(const char * path) {
    ifstream f(path, ios::binary | ios::ate);
    require(f && f.tellg() == 914081088, "expected synthetic 1B Q4_0 fixture");
    f.seekg(0);
    vector<char> buf(1 << 20);
    Sha256 h;
    while (f.read(buf.data(), buf.size()) || f.gcount()) h.add(buf.data(), f.gcount());
    require(f.eof() && h.finish() == fixture_sha, "fixture hash mismatch");
}

template<size_t N> string digest(const array<llama_token, N> & tokens) {
    Sha256 hash;
    for (uint32_t x : tokens) {
        const uint8_t le[] = {uint8_t(x), uint8_t(x >> 8), uint8_t(x >> 16), uint8_t(x >> 24)};
        hash.add(le, sizeof(le));
    }
    return hash.finish();
}

Prompts make_prompts() {
    Prompts result{};
    // BOS, then sample without replacement, skipping control and byte tokens.
    uint32_t state = seed;
    vector<bool> used(vocab_size, false);
    auto draw = [&]() {
        for (;;) {
            state ^= state << 13;
            state ^= state >> 17;
            state ^= state << 5;
            const llama_token id = 259 + state % (vocab_size - 259);
            if (!used[id]) {
                used[id] = true;
                return id;
            }
        }
    };
    result[0] = 1;
    generate_n(result.begin() + 1, shared - 1, draw);
    for (int q = 0; q < questions; ++q) {
        auto start = result.begin() + q * prompt;
        if (q) copy_n(result.begin(), shared, start);
        generate_n(start + shared, unique_n, draw);
    }
    require(digest(result) == input_sha, "prompt digest mismatch");
    return result;
}

// Only retain aggregate offload confirmation. Backend logs may contain local paths.
atomic<bool> offloaded{false};
void capture(ggml_log_level, const char * text, void *) {
    if (text && strstr(text, "offloaded 17/17 layers to GPU")) offloaded = true;
}

ggml_backend_dev_t find_gpu() {
    for (size_t i = 0; i < ggml_backend_dev_count(); ++i) {
        auto d = ggml_backend_dev_get(i);
        auto kind = ggml_backend_dev_type(d);
        if (kind != GGML_BACKEND_DEVICE_TYPE_GPU && kind != GGML_BACKEND_DEVICE_TYPE_IGPU) continue;
        string_view reg(ggml_backend_reg_name(ggml_backend_dev_backend_reg(d)));
        string_view name(ggml_backend_dev_description(d));
#ifdef __APPLE__
        if (reg != "Metal" && reg != "MTL") continue;
#else
        if (reg != "Vulkan" && reg != "Vulkan0") continue;
#endif
        if (name.find("Apple") != string_view::npos) return d;
    }
    throw runtime_error("Apple GPU unavailable for required backend");
}

struct Engine {
    ggml_backend_dev_t devices[2] = {find_gpu(), nullptr};
    unique_ptr<llama_model, decltype(&llama_model_free)> model{nullptr, llama_model_free};
    unique_ptr<llama_context, decltype(&llama_free)> ctx{nullptr, llama_free};
    llama_memory_t mem;
    llama_batch batch{};
    explicit Engine(const char * path, bool forked = false) {
        llama_model_params mp = llama_model_default_params();
        mp.devices = devices;
        mp.n_gpu_layers = 99;
        mp.split_mode = LLAMA_SPLIT_MODE_NONE;
        mp.load_mode = LLAMA_LOAD_MODE_MMAP;
        model.reset(llama_model_load_from_file(path, mp));
        require(model && offloaded, "failed to verify 17/17 layers on GPU");
        auto vocab = llama_model_get_vocab(model.get());
        require(llama_vocab_n_tokens(vocab) == vocab_size && llama_vocab_bos(vocab) == 1, "vocab mismatch");
        auto cp = llama_context_default_params();
        cp.n_ctx = cp.n_batch = 2048;
        cp.n_ubatch = 512;
        cp.n_seq_max = forked ? questions : 1;
        if (forked) cp.kv_unified = true;
        cp.n_threads = cp.n_threads_batch = 6;
        cp.type_k = cp.type_v = GGML_TYPE_F16;
        cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_DISABLED;
        cp.offload_kqv = true;
        cp.no_perf = true;
        ctx.reset(llama_init_from_model(model.get(), cp));
        require(ctx && llama_n_ctx(ctx.get()) == 2048 && llama_n_batch(ctx.get()) == 2048 &&
                llama_n_ubatch(ctx.get()) == 512, "context unavailable or resized");
        if (forked) require(llama_n_seq_max(ctx.get()) == questions &&
                            llama_n_ctx_seq(ctx.get()) >= prompt + generated, "unified KV unavailable");
        mem = llama_get_memory(ctx.get());
        require(mem, "missing KV cache");
        batch = llama_batch_init(prompt, 0, 1);
    }
    ~Engine() { llama_batch_free(batch); }

    void eval(const llama_token * tokens, int n, int pos, bool need_logits = true) {
        batch.n_tokens = n;
        for (int i = 0; i < n; ++i) {
            batch.token[i] = tokens[i];
            batch.pos[i] = pos + i;
            batch.n_seq_id[i] = 1;
            batch.seq_id[i][0] = 0;
            batch.logits[i] = need_logits && i == n - 1;
        }
        require(llama_decode(ctx.get(), batch) == 0, "decode failed");
    }

    llama_token greedy(int index = -1) {
        llama_synchronize(ctx.get());
        const float * scores = llama_get_logits_ith(ctx.get(), index);
        require(scores, "missing logits");
        llama_token best = 0;
        for (int i = 0; i < vocab_size; ++i) {
            require(isfinite(scores[i]), "non-finite logits");
            if (scores[i] > scores[best]) best = i;
        }
        return best;
    }

    void check_positions(int last) {
        require(llama_memory_seq_pos_max(mem, 0) == last &&
                (last < 0 || llama_memory_seq_pos_min(mem, 0) == 0), "unexpected KV bounds");
    }
};

struct Group {
    int64_t duration_ns{};
    array<int64_t, questions> first{}, total{};
    Answers answers{};
};

Group run_group(Engine & engine, const Prompts & inputs, string_view mode) {
    Group g;
    const auto start = now_ns();
    for (int q = 0; q < questions; ++q) {
        const auto question_start = now_ns();
        const auto tokens = inputs.data() + q * prompt;
        const bool hit = q && mode == "reuse";
        if (hit) {
            require(equal(tokens, tokens + shared, inputs.begin()), "prefix changed");
            require(llama_memory_seq_rm(engine.mem, 0, shared, -1), "KV trim failed");
            engine.check_positions(shared - 1);
        } else {
            llama_memory_clear(engine.mem, false);
            engine.check_positions(-1);
        }
        if (mode == "whole") {
            engine.eval(tokens, prompt, 0);
        } else {
            if (!hit) engine.eval(tokens, shared, 0, false);
            engine.eval(tokens + shared, unique_n, shared);
        }
        auto out = g.answers.data() + q * generated;
        out[0] = engine.greedy();
        g.first[q] = now_ns() - question_start;
        // Five greedy selections need four further evaluations. No sixth token.
        for (int i = 1; i < generated; ++i) {
            engine.eval(out + i - 1, 1, prompt + i - 1);
            out[i] = engine.greedy();
        }
        engine.check_positions(prompt + generated - 2);
        g.total[q] = now_ns() - question_start;
    }
    g.duration_ns = now_ns() - start;
    return g;
}

void emit_times(const array<int64_t, questions> & values) {
    cout << '[';
    for (int i = 0; i < questions; ++i) cout << (i ? "," : "") << values[i];
    cout << ']';
}

void gate(string_view expected) {
    string line;
    require(getline(cin, line) && line == expected, "gate closed or wrong response");
}

void job(Engine & engine, const Prompts & inputs, const Answers & correct, string_view mode, int groups) {
    vector<Group> rows(groups);
    const auto start = now_ns();
    cout << "{\"event\":\"start\",\"mode\":\"" << mode << "\",\"groups\":" << groups
         << ",\"monotonic_ns\":" << start << "}" << endl;
    for (auto & g : rows) {
        g = run_group(engine, inputs, mode);
        require(g.answers == correct, "timed output differs from whole reference");
    }
    const auto end = now_ns();
    cout << "{\"event\":\"end\",\"mode\":\"" << mode << "\",\"groups\":" << groups
         << ",\"monotonic_ns\":" << end << "}" << endl;
    for (int i = 0; i < groups; ++i) {
        auto & g = rows[i];
        cout << "{\"event\":\"group\",\"mode\":\"" << mode << "\",\"index\":" << i
             << ",\"duration_ns\":" << g.duration_ns << ",\"first_ns\":";
        emit_times(g.first);
        cout << ",\"total_ns\":";
        emit_times(g.total);
        cout << ",\"output_sha256\":\"" << digest(g.answers) << "\"}" << '\n';
    }
    cout << flush;
}

string safe_version(const char * value) {
    string s(value ? value : "");
    if (s.empty() || s.size() > 40 ||
        s.find_first_not_of("0123456789abcdefABCDEF.-+") != string::npos) return "unknown";
    return s;
}

#include "lanes.h"

void run(int argc, char ** argv) {
    if (argc >= 3 && (string_view(argv[2]) == "--fork-check" || string_view(argv[2]) == "--fork")) {
        run_forks(argc,argv);
        return;
    }
    const char * usage = "usage: llama-prefix --check | fixture.gguf --smoke | fixture.gguf whole|split|reuse|all 1..8 [--gate]";
    const bool check = argc == 2 && string_view(argv[1]) == "--check";
    const bool smoke = argc == 3 && string_view(argv[2]) == "--smoke";
    const bool gated = argc == 5 && string_view(argv[4]) == "--gate";
    require(check || smoke || argc == 4 || gated, usage);
    const auto inputs = make_prompts();
    const string commit = safe_version(llama_commit());
    require(llama_build_number() == 10280 && commit.substr(0, 9) == "61881b1f7", "expected llama.cpp b10280 61881b1f7");
    if (check) {
        cout << "{\"event\":\"check\",\"input_sha256\":\"" << input_sha << "\"}" << endl;
        return;
    }
    const string_view mode = smoke ? "smoke" : argv[2];
    int groups = 0;
    if (!smoke) {
        const string_view count = argv[3];
        require(count.size() == 1 && count[0] >= '1' && count[0] <= '8', usage);
        groups = count[0] - '0';
        require(mode == "whole" || mode == "split" || mode == "reuse" || (mode == "all" && !gated), usage);
    }
    check_fixture(argv[1]);
    llama_log_set(capture, nullptr);
    ggml_log_set(capture, nullptr);
    ggml_backend_load_all();
    llama_backend_init();
    struct BackendCleanup { ~BackendCleanup() { llama_backend_free(); } } cleanup;
    Engine engine(argv[1]);
    const auto reference = run_group(engine, inputs, "whole").answers;
    require(run_group(engine, inputs, "split").answers == reference, "split differs from whole reference");
    require(run_group(engine, inputs, "reuse").answers == reference, "reuse differs from whole reference");
    llama_memory_clear(engine.mem, false);
    cout << "{\"event\":\"" << (smoke ? "smoke" : "ready")
         << "\",\"protocol\":1,\"mode\":\"" << mode << "\",\"groups\":" << groups
         << ",\"backend\":\"" << backend << "\",\"build\":10280,\"commit\":\"" << commit
         << "\",\"ggml_version\":\"" << safe_version(ggml_version())
         << "\",\"ggml_commit\":\"" << safe_version(ggml_commit())
         << "\",\"fixture_sha256\":\"" << fixture_sha << "\",\"input_sha256\":\"" << input_sha
         << "\",\"output_sha256\":\"" << digest(reference) << "\",\"seed\":" << seed
         << ",\"questions\":4,\"shared\":1050,\"unique\":29,\"generated\":5"
         << ",\"ctx\":2048,\"batch\":2048,\"ubatch\":512,\"threads\":6,\"gpu_layers\":99"
         << ",\"offloaded\":17,\"kv\":\"f16\",\"flash_attention\":false,\"warmup_groups\":3}" << endl;
    if (smoke) return;
    if (gated) gate("go");
    for (auto item : {"whole", "split", "reuse"}) {
        if (mode == "all" || mode == item) job(engine, inputs, reference, item, groups);
    }
    if (gated) gate("done");
    cout << "{\"event\":\"complete\",\"checked_ids\":" << generated * questions * groups * (mode == "all" ? 3 : 1)
         << "}" << endl;
}
}  // namespace

int main(int argc, char ** argv) {
    try {
        run(argc, argv);
        return 0;
    } catch (const exception & e) {
        cerr << "llama-prefix: " << e.what() << endl;
        return 1;
    }
}
