// SPDX-License-Identifier: MIT
#include "source.h"
#define BACKEND "vulkan"
static struct Context backend;
static VkCommandBuffer cmds[5];
static VkFence fences[5];

static void initialize(int argc,char **argv,int check,int real) {
    if (argc!=5 || real) fail("local Vulkan fixture and two validated modules required");
    init(&backend,!check,real);
    if (!backend.has_subgroups || (!check && !backend.timestamps)) fail("subgroups or timestamps");
    compile(&backend,argv[3],0);
    compile(&backend,argv[4],1);
    data=backend.d;
    VkCommandBufferAllocateInfo a={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=backend.pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=5};
    VK(vkAllocateCommandBuffers(backend.device,&a,cmds));
    VkFenceCreateInfo f={.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    for (int k=0;k<5;k++) VK(vkCreateFence(backend.device,&f,NULL,fences+k));
}

static void finish_commands(unsigned first,unsigned count) {
    if (count) VK(vkWaitForFences(backend.device,count,fences+first,VK_TRUE,10000000000ull));
}

static Sample execute(const Work *p,int profile) {
    Sample t={0};
    struct Context *ctx=&backend;
    profile=profile && ctx->timestamps;
    const uint64_t begin=stamp();
    VK(vkResetCommandPool(ctx->device,ctx->pool,0));
    VK(vkResetFences(ctx->device,p->commands,fences));
    for (unsigned i=0;i<p->count;i++) {
        unsigned k=p->commands==1 ? 0 : i,op=p->ops[i];
        VkCommandBuffer cb=cmds[k];
        if (!i || p->commands>1) {
            VkCommandBufferBeginInfo a={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
                .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
            VK(vkBeginCommandBuffer(cb,&a));
            if (profile) {
                vkCmdResetQueryPool(cb,ctx->timestamps,2*k,2);
                vkCmdWriteTimestamp(cb,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,ctx->timestamps,2*k);
            }
            vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_COMPUTE,ctx->layout,0,1,&ctx->set,0,NULL);
        }
        VkPipeline pipeline=(p->reductions&(1u<<op)) ? ctx->subgroup[op] : ctx->ops[op];
        vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_COMPUTE,pipeline);
        vkCmdDispatch(cb,grid[op],1,1);
        // Each stage is eventually checked on the host, including intermediates.
        VkMemoryBarrier visible={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
            .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,
            .dstAccessMask=VK_ACCESS_HOST_READ_BIT|VK_ACCESS_SHADER_READ_BIT};
        vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
            VK_PIPELINE_STAGE_HOST_BIT|VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&visible,0,NULL,0,NULL);
        if (i+1==p->count || p->commands>1) {
            if (profile)
                vkCmdWriteTimestamp(cb,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,ctx->timestamps,2*k+1);
            VK(vkEndCommandBuffer(cb));
        }
    }
    t.encode=stamp()-begin;
    for (unsigned k=0;k<p->commands;k++) {
        VkSubmitInfo s={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=cmds+k};
        uint64_t a=stamp();
        VkResult code=vkQueueSubmit(ctx->queue,1,&s,fences[k]);
        t.submit+=stamp()-a;
        if (code!=VK_SUCCESS) {
            if (code!=VK_ERROR_DEVICE_LOST) finish_commands(0,k);
            fail("expert submit");
        }
        if (p->waits>1 || k+1==p->commands) {
            a=stamp();
            if (p->waits>1) finish_commands(k,1);
            else finish_commands(0,p->commands);
            t.wait+=stamp()-a;
        }
    }
    t.wall=stamp()-begin;
    for (unsigned k=0;k<p->commands;k++) VK(vkGetFenceStatus(ctx->device,fences[k]));
    if (profile) {
        uint64_t ticks[10],mask=UINT64_MAX>>(64-ctx->valid_bits);
        VK(vkGetQueryPoolResults(ctx->device,ctx->timestamps,0,p->commands*2,sizeof ticks,ticks,
            sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));
        for (unsigned k=0;k<p->commands;k++) {
            uint64_t delta=(ticks[2*k+1]-ticks[2*k])&mask;
            t.sum+=llround(delta*ctx->ns_per_tick);
        }
        t.span=llround(((ticks[p->commands*2-1]-ticks[0])&mask)*ctx->ns_per_tick);
    }
    return t;
}

static void shutdown_backend(void) {
    for (unsigned k=0;k<5;k++) vkDestroyFence(backend.device,fences[k],NULL);
    release(&backend);
}
