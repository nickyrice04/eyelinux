// SPDX-License-Identifier: MIT
// Equal-length requests with one shared, request-local evaluated prefix.
// Included inside prefix.cpp so both protocols use the same fixture and runtime.
constexpr auto pinned_answers="852b2797b990ddac66efe8fe592a1dea3213cde8d77be666bed140ebeaa2effc";
constexpr array<string_view,4> schedules{"serial","pairs","four","lead"};
using Lanes = vector<int>;

void bounds(Engine & e, int seq, int last) {
    require(llama_memory_seq_pos_max(e.mem,seq)==last &&
            (last<0 || llama_memory_seq_pos_min(e.mem,seq)==0),"different sequence bounds");
}

void fork_begin(Engine & e, const Prompts & in) {
    for (int q=1;q<questions;++q)
        require(equal(in.begin(),in.begin()+shared,in.begin()+q*prompt),"different prefix");
    llama_memory_clear(e.mem,false);
    for (int i=0;i<questions;++i) bounds(e,i,-1);
    e.eval(in.data(),shared,0,false);
    llama_synchronize(e.ctx.get());
    bounds(e,0,shared-1);
    for (int i=1;i<questions;++i) {
        llama_memory_seq_cp(e.mem,0,i,0,shared);
        bounds(e,i,shared-1);
    }
}

void fork_step(Engine & e, const Prompts & in, const Lanes & lanes,
               int step, Answers & answers) {
    require(!lanes.empty() && lanes.size()<=questions && step>=0 && step<generated,"bad fork step");
    auto & b=e.batch;
    b.n_tokens=0;
    const int n=step ? 1 : unique_n;
    const int pos=step ? prompt+step-1 : shared;
    array<bool,questions> seen{};
    for (int q:lanes) {
        require(q>=0 && q<questions && !seen[q],"invalid or repeated lane");
        seen[q]=true;
        bounds(e,q,pos-1);
        for (int i=0;i<n;++i) {
            int k=b.n_tokens++;
            b.token[k]=step ? answers[q*generated+step-1] : in[q*prompt+pos+i];
            b.n_seq_id[k]=1;
            b.seq_id[k][0]=q;
            b.pos[k]=pos+i;
            b.logits[k]=i==n-1;
        }
    }
    require(llama_decode(e.ctx.get(),b)==0,"multi-sequence decode");
    llama_synchronize(e.ctx.get());
    for (size_t i=0;i<lanes.size();++i) {
        int q=lanes[i];
        answers[q*generated+step]=e.greedy(int((i+1)*n-1));
        bounds(e,q,pos+n-1);
    }
}

Group fork_group(Engine & e, const Prompts & in, string_view mode, int rotation) {
    Group g;
    const auto begin=now_ns();
    fork_begin(e,in);
    for (int offset=0;offset<questions;) {
        int width=mode=="serial" ? 1 : mode=="pairs" ? 2 : mode=="four" ? 4 : offset ? 3 : 1;
        Lanes batch;
        for (int j=0;j<width;++j) batch.push_back((offset+j+rotation)%questions);
        for (int step=0;step<generated;++step) {
            fork_step(e,in,batch,step,g.answers);
            const auto elapsed=now_ns()-begin;
            for (int j=0;j<width;++j) {
                if (!step) g.first[offset+j]=elapsed;
                if (step==generated-1) g.total[offset+j]=elapsed;
            }
        }
        offset+=width;
    }
    g.duration_ns=now_ns()-begin;
    return g;
}

// Cancel one consumer only after finishing its most recent submitted step.
// Complete its siblings without the cancelled history, then reuse that ID
// from the original prefix and demand the same output as a fresh request.
void fork_cancel(Engine & e, const Prompts & in, const Answers & correct, int q, int after) {
    fork_begin(e,in);
    Answers result{};
    Lanes live{0,1,2,3};
    for (int i=0;i<after;++i) fork_step(e,in,live,i,result);
    require(equal(result.begin()+q*generated,result.begin()+q*generated+after,
                  correct.begin()+q*generated),"wrong partial answer");
    llama_synchronize(e.ctx.get());
    require(llama_memory_seq_rm(e.mem,q,0,-1),"removing cancelled lane");
    bounds(e,q,-1);
    live.erase(live.begin()+q);
    for (int i=after;i<generated;++i) fork_step(e,in,live,i,result);
    bounds(e,q,-1);
    fill_n(result.begin()+q*generated,generated,-1);
    llama_memory_seq_cp(e.mem,live.front(),q,0,shared);
    bounds(e,q,shared-1);
    for (int i=0;i<generated;++i) fork_step(e,in,Lanes{q},i,result);
    require(result==correct,"sibling or reused answer changed");
}

void run_forks(int argc,char **argv) {
    const bool check=string_view(argv[2])=="--fork-check";
    require((check && argc==3) || (!check && argc==5 && string_view(argv[4])=="--gate"),
            "fixture.gguf --fork-check | --fork serial|pairs|four|lead --gate");
    const string_view mode=check ? "check" : argv[3];
    require(check || find(schedules.begin(),schedules.end(),mode)!=schedules.end(),"unknown schedule");
    const auto in=make_prompts();
    const string commit=safe_version(llama_commit());
    require(llama_build_number()==10280 && commit.substr(0,9)=="61881b1f7","expected b10280");
    check_fixture(argv[1]);
    llama_log_set(capture,nullptr);
    ggml_log_set(capture,nullptr);
    ggml_backend_load_all();
    llama_backend_init();
    struct Cleanup { ~Cleanup() { llama_backend_free(); } } cleanup;
    Engine engine(argv[1],true);
    const Answers reference=run_group(engine,in,"whole").answers;
    require(digest(reference)==pinned_answers,"baseline differs from pinned selections");
    for (auto policy:schedules)
        require(fork_group(engine,in,policy,0).answers==reference,"fork differs from whole reference");
    if (check) {
        for (int q=0;q<questions;++q) for (int after:{0,1,3,5})
            fork_cancel(engine,in,reference,q,after);
        auto changed=in;
        ++changed[prompt+shared-1];
        bool rejected=false;
        try { fork_begin(engine,changed); }
        catch (const runtime_error & r) {
            if (string_view(r.what())!="different prefix") throw;
            rejected=true;
        }
        require(rejected && fork_group(engine,in,"lead",3).answers==reference,"failed isolation check");
    }
    llama_memory_clear(engine.mem,false);
    cout << "{\"event\":\"" << (check ? "checked" : "ready") << "\",\"protocol\":1,\"mode\":\"" << mode
         << "\",\"backend\":\"" << backend << "\",\"build\":10280,\"commit\":\"" << commit
         << "\",\"fixture_sha256\":\"" << fixture_sha << "\",\"input_sha256\":\"" << input_sha
         << "\",\"output_sha256\":\"" << digest(reference)
         << "\",\"ctx\":2048,\"unified\":true,\"offloaded\":17,\"sequences\":4,\"cancel_cases\":"
         << (check ? 16 : 0) << "}" << endl;
    if (check) return;
    gate("go");
    array<Group,8> rows{};
    cout << "{\"event\":\"start\"}" << endl;
    for (size_t i=0;i<rows.size();++i) {
        rows[i]=fork_group(engine,in,mode,int(i%questions));
        require(rows[i].answers==reference,"timed group drift");
    }
    cout << "{\"event\":\"end\"}" << endl;
    gate("done");
    for (size_t i=0;i<rows.size();++i) {
        const Group & g=rows[i];
        cout << "{\"event\":\"group\",\"index\":" << i << ",\"rotation\":" << i%questions
             << ",\"duration_ns\":" << g.duration_ns << ",\"first_ns\":";
        emit_times(g.first);
        cout << ",\"total_ns\":";
        emit_times(g.total);
        cout << ",\"output_sha256\":\"" << digest(g.answers) << "\"}\n";
    }
    cout << "{\"event\":\"complete\",\"checked_ids\":160}" << endl;
}
