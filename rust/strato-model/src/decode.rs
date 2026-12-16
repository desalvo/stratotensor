// SPDX-License-Identifier: EUPL-1.2
//! Scalar decoding of selected GGML formats into FP32. Not a fast inference kernel.
use std::io::{self,Read,Seek};
use crate::{Directory,read_tensor,block_layout,invalid};
fn half(bytes:&[u8])->f32{
    let h=u16::from_le_bytes([bytes[0],bytes[1]]);
    let sign=if h&0x8000!=0{-1.0}else{1.0};
    let exp=((h>>10)&31) as i32;
    let frac=(h&1023) as f32;
    match exp{
        0=>sign*frac*2.0f32.powi(-24),
        31=>if frac==0.0{sign*f32::INFINITY}else{f32::NAN},
        _=>sign*(1.0+frac/1024.0)*2.0f32.powi(exp-15)
    }
}
/// Decode contiguous complete blocks. Caller must validate row geometry separately.
/// Supported layouts: F32, F16, BF16, Q4_0, Q4_1, Q5_0, Q5_1, Q8_0, Q4_K, Q5_K and Q6_K.
/// See pinned GGML format definitions in docs/decoder.md.
pub fn decode_blocks(kind:u32,raw:&[u8],budget:u64)->io::Result<Vec<f32>>{
    if !matches!(kind,0|1|2|3|6|7|8|12|13|14|30){return Err(invalid("unsupported numerical tensor type"));}
    let (width,bytes)=block_layout(kind).ok_or_else(||invalid("unknown layout"))?;
    if raw.is_empty()||raw.len()%(bytes as usize)!=0{return Err(invalid("incomplete block"));}
    let n=(raw.len() as u64/bytes).checked_mul(width).ok_or_else(||invalid("decoded size overflow"))?;
    let size=n.checked_mul(4).ok_or_else(||invalid("decoded size overflow"))?;
    if size>budget||size>isize::MAX as u64{return Err(invalid("decoded tensor exceeds budget"));}
    let mut out=Vec::new();
    out.try_reserve_exact(n as usize).map_err(|_|invalid("decoded tensor allocation failed"))?;
    for block in raw.chunks_exact(bytes as usize){
        match kind{
            0=>out.push(f32::from_le_bytes(block.try_into().map_err(|_|invalid("FP32 size"))?)),
            1=>out.push(half(block)),
            30=>out.push(f32::from_bits(u32::from(u16::from_le_bytes([block[0],block[1]]))<<16)),
            2=>{
                let d=half(block);
                for i in 0..32{
                    let packed=block[2+i%16];
                    let code=if i<16{packed&15}else{packed>>4};
                    out.push(d*f32::from(i16::from(code)-8));
                }
            },
            3|6|7=>{
                let d=half(block);
                let affine=kind!=6;
                let minimum=if affine{half(&block[2..4])}else{0.0};
                let start=if affine{4}else{2};
                let (high,qstart)=if kind==3{(0u32,start)}else{
                    (u32::from_le_bytes(block[start..start+4].try_into().map_err(|_|invalid("Q5 high bits"))?),start+4)
                };
                for i in 0..32{
                    let p=block[qstart+i%16];
                    let low=if i<16{p&15}else{p>>4};
                    let code=i16::from(low)+if kind==3{0}else{((high>>i)&1) as i16*16};
                    out.push(d*f32::from(code-if affine{0}else{16})+minimum);
                }
            },
            8=>{
                let d=half(block);
                out.extend(block[2..].iter().map(|&q|d*f32::from(q as i8)));
            },
            12|13=>{
                let d=half(&block[..2]);let minimum=half(&block[2..4]);
                let s=&block[4..16];let q=&block[if kind==13{48}else{16}..];
                for i in 0..256{
                    let group=i/32;
                    let (scale,offset)=if group<4{(s[group]&63,s[group+4]&63)}
                        else{((s[group+4]&15)|((s[group-4]>>6)<<4),
                              (s[group+4]>>4)|((s[group]>>6)<<4))};
                    let packed=q[(group/2)*32+i%32];
                    let low=if group%2==0{packed&15}else{packed>>4};
                    let code=low|if kind==13{((block[16+i%32]>>group)&1)<<4}else{0};
                    out.push(d*f32::from(scale)*f32::from(code)-minimum*f32::from(offset));
                }
            },
            14=>{
                let d=half(&block[208..210]);
                for i in 0..256{
                    let half_block=i/128;let j=i%128;let group=j/32;let lane=j%32;
                    let low=block[half_block*64+(group%2)*32+lane];
                    let low=if group<2{low&15}else{low>>4};
                    let high=(block[128+half_block*32+lane]>>(2*group))&3;
                    let code=i16::from(low|(high<<4))-32;
                    let scale=block[192+i/16] as i8;
                    out.push(d*f32::from(scale)*f32::from(code));
                }
            },
            _=>return Err(invalid("unsupported numerical tensor type"))
        }
    }
    if out.len()!=n as usize||out.iter().any(|x|!x.is_finite()){return Err(invalid("nonfinite or malformed decoded tensor"));}
    Ok(out)
}
/// Read and decode one tensor, with an aggregate budget for raw and FP32 buffers.
/// Directory parsing, allocator overhead and caller-held tensors are excluded.
pub fn read_decoded<R:Read+Seek>(source:&mut R,d:&Directory,index:usize,budget:u64)->io::Result<Vec<f32>>{
    let t=d.tensors.get(index).ok_or_else(||invalid("unknown tensor index"))?;
    let (width,bytes)=block_layout(t.ggml_type).ok_or_else(||invalid("unsupported layout"))?;
    let n=t.dimensions.iter().try_fold(1u64,|acc,&v|acc.checked_mul(v)).ok_or_else(||invalid("size overflow"))?;
    let decoded=n.checked_mul(4).ok_or_else(||invalid("size overflow"))?;
    let raw_bytes=(n/width).checked_mul(bytes).ok_or_else(||invalid("size overflow"))?;
    if decoded>budget||raw_bytes>budget-decoded{return Err(invalid("combined decode budget exceeded"));}
    let raw=read_tensor(source,d,index,raw_bytes)?;
    decode_blocks(t.ggml_type,&raw,budget-raw_bytes)
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn floating_formats(){
        assert_eq!(decode_blocks(1,&[0,60,0,192,1,0],12).unwrap(),vec![1.0,-2.0,2.0f32.powi(-24)]);
        assert_eq!(decode_blocks(30,&[128,63,0,192],8).unwrap(),vec![1.0,-2.0]);
        assert!(decode_blocks(1,&[0,124],4).is_err());
        assert!(decode_blocks(0,&f32::NAN.to_le_bytes(),4).is_err());
    }
    #[test]fn small_blocks(){
        let mut b=[0xF0;18];b[..2].copy_from_slice(&[0,60]);
        let x=decode_blocks(2,&b,128).unwrap();
        assert_eq!(&x[..16],&[-8.0;16]);assert_eq!(&x[16..],&[7.0;16]);
        let mut b=[255;34];b[..2].copy_from_slice(&[0,60]);
        assert_eq!(decode_blocks(8,&b,128).unwrap(),vec![-1.0;32]);
        assert!(decode_blocks(2,&b[..17],128).is_err());
    }
    #[test]fn affine_and_five_bit_blocks(){
        let mut a=[0x21u8;20];a[..4].copy_from_slice(&[0,60,0,192]);
        let x=decode_blocks(3,&a,128).unwrap();
        assert_eq!(&x[..16],&[-1.0;16]);assert_eq!(&x[16..],&[0.0;16]);
        let mut b=[0x21u8;22];b[..6].copy_from_slice(&[0,60,255,255,0,0]);
        let x=decode_blocks(6,&b,128).unwrap();
        assert_eq!(&x[..16],&[1.0;16]);assert_eq!(&x[16..],&[-14.0;16]);
        let mut c=[0x21u8;24];c[..8].copy_from_slice(&[0,60,0,192,255,255,0,0]);
        let x=decode_blocks(7,&c,128).unwrap();
        assert_eq!(&x[..16],&[15.0;16]);assert_eq!(&x[16..],&[0.0;16]);
        let mut k=[0u8;176];k[..4].copy_from_slice(&[0,60,0,60]);
        k[4..8].fill(0x42);k[8..12].fill(0x81);k[12..16].fill(0x43);
        k[16..48].fill(0x81);k[48..].fill(0x21);
        let x=decode_blocks(13,&k,1024).unwrap();
        assert_eq!(x[0],33.0);assert_eq!(x[32],3.0);assert_eq!(x[224],306.0);
    }
    #[test]fn k_blocks(){
        let mut b=[0u8;144];
        b[0..4].copy_from_slice(&[0,60,0,60]);
        b[4..8].fill(0b01000010); // scale 2, upper bits for groups 4..7
        b[8..12].fill(0b10000001); // min 1, upper bits for groups 4..7
        b[12..16].fill(0x43); // high group scale 19, min 36
        b[16..].fill(0x21);
        let x=decode_blocks(12,&b,1024).unwrap();
        assert_eq!(&x[0..32],&[1.0;32]);assert_eq!(&x[32..64],&[3.0;32]);
        assert_eq!(&x[128..160],&[-17.0;32]);assert_eq!(&x[160..192],&[2.0;32]);
        let mut b=[0u8;210];
        b[0..128].fill(0x21);b[128..192].fill(0b11100100);
        for i in 0..16{b[192+i]=(i as i8-8) as u8;}
        b[208..].copy_from_slice(&[0,60]);
        let x=decode_blocks(14,&b,1024).unwrap();
        assert_eq!(x[0],248.0);assert_eq!(x[16],217.0);
        assert_eq!(x[32],90.0);assert_eq!(x[64],-8.0);
        assert_eq!(x[96],-36.0);assert_eq!(x[128],0.0);
        assert_eq!(x[255],126.0);
        assert!(decode_blocks(14,&b,1023).is_err());
        assert!(decode_blocks(99,&b,1024).is_err());
    }
}
